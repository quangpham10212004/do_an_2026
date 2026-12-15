/**
 * API proxy (Backend-for-Frontend):
 * - Khi GATEWAY_URL có (production/docker): forward toàn bộ /api/<service>/... tới
 *   gateway-service — rate limit, JWT validation, circuit breaker đều xử lý ở đó.
 * - Khi không có GATEWAY_URL (dev local chạy từng service riêng): forward thẳng tới
 *   từng service (hành vi cũ, backward compat).
 * - Endpoint /internal/* của các service KHÔNG bao giờ được expose qua đây.
 */
const GATEWAY_URL = process.env.GATEWAY_URL || "";

const SERVICES: Record<string, string> = {
  auth: process.env.AUTH_SERVICE_URL || "http://localhost:8081",
  profile: process.env.PROFILE_SERVICE_URL || "http://localhost:8082",
  mentoring: process.env.MENTORING_SERVICE_URL || "http://localhost:8083",
  // /api/notifications/preferences do mentoring-service phục vụ (sở hữu thông báo)
  notifications: process.env.MENTORING_SERVICE_URL || "http://localhost:8083",
  payment: process.env.PAYMENT_SERVICE_URL || "http://localhost:8084",
  learning: process.env.LEARNING_SERVICE_URL || "http://localhost:8085",
  matching: process.env.MATCHING_SERVICE_URL || "http://localhost:8090",
  ai: process.env.AI_SERVICE_URL || "http://localhost:8091",
};

export const dynamic = "force-dynamic";

type RouteContext = { params: { service: string; path: string[] } };

async function proxy(request: Request, { params }: RouteContext): Promise<Response> {
  const url = new URL(request.url);
  const pathStr = params.path.map(encodeURIComponent).join("/");
  const qs = url.search;

  // Khi có GATEWAY_URL: forward toàn bộ qua gateway; gateway tự lo routing + bảo mật.
  // Khi không có: forward thẳng tới từng service (dev local).
  let target: string;
  if (GATEWAY_URL) {
    target = `${GATEWAY_URL}/api/${params.service}/${pathStr}${qs}`;
  } else {
    const base = SERVICES[params.service];
    if (!base) {
      return Response.json({ error: { code: "NOT_FOUND", message: "Unknown service" } }, { status: 404 });
    }
    target = `${base}/api/${params.service}/${pathStr}${qs}`;
  }

  const headers = new Headers();
  // idempotency-key: US-13 — POST /api/payment/charge bắt buộc header này
  // range: phát video (GET /api/ai/verification/videos/{id}/stream) cần tua được
  for (const name of ["authorization", "content-type", "accept", "idempotency-key", "range", "x-duration-seconds", "x-video-consent"]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  // US-46 (NFR-17): một X-Request-Id cho cả chuỗi browser → frontend → gateway → service
  const requestId = request.headers.get("x-request-id") || crypto.randomUUID();
  headers.set("x-request-id", requestId);
  // NFR-10: truyền IP thật của browser xuống gateway để rate limit theo IP
  const clientIp = request.headers.get("x-forwarded-for") || request.headers.get("x-real-ip");
  if (clientIp) headers.set("x-forwarded-for", clientIp);
  // Gateway chỉ tin x-forwarded-for của request mang đúng secret này (client-ip.js đã ghi đè giá trị client tự đặt)
  if (GATEWAY_URL) headers.set("x-proxy-secret", process.env.GATEWAY_PROXY_SECRET || "dev-proxy-secret");

  const hasBody = !["GET", "HEAD"].includes(request.method);
  try {
    const upstream = await fetch(target, {
      method: request.method,
      headers,
      body: hasBody ? await request.arrayBuffer() : undefined,
      cache: "no-store",
    });
    const responseHeaders = new Headers();
    for (const name of [
      "content-type", "content-disposition", "cache-control",
      "retry-after", "x-request-id",
      "x-ratelimit-limit", "x-ratelimit-remaining",   // gateway rate-limit info
    ]) {
      const value = upstream.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    // Video: chuyển tiếp dạng stream (không đệm cả file vào bộ nhớ) cùng Range / Content-Range
    if (params.service === "ai" && /^verification\/(?:answer-)?videos\/[^/]+\/stream$/.test(params.path.join("/"))) {
      for (const name of ["accept-ranges", "content-range", "content-length"]) {
        const value = upstream.headers.get(name);
        if (value) responseHeaders.set(name, value);
      }
      return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
    }
    const body = upstream.status === 204 ? null : await upstream.arrayBuffer();
    return new Response(body, { status: upstream.status, headers: responseHeaders });
  } catch {
    return Response.json(
      { error: { code: "SERVICE_UNAVAILABLE", message: `Dịch vụ ${params.service} tạm thời không khả dụng` } },
      { status: 503 },
    );
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
