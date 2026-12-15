// Nạp trước server Next (node -r ./client-ip.js server.js): X-Forwarded-For do trình duyệt tự đặt không được tin.
// TRUSTED_PROXY_HOPS = số reverse proxy đứng trước frontend; 0 thì lấy địa chỉ kết nối TCP.
const http = require("http");

function clientIp(header, remoteAddress, hops) {
  if (hops > 0 && header) {
    const chain = String(header).split(",").map((s) => s.trim()).filter(Boolean);
    if (chain.length) return chain[Math.max(chain.length - hops, 0)];
  }
  return remoteAddress || "unknown";
}

const hops = Number(process.env.TRUSTED_PROXY_HOPS) || 0;
const emit = http.Server.prototype.emit;
http.Server.prototype.emit = function (event, req, ...rest) {
  if (event === "request" || event === "upgrade") {
    req.headers["x-forwarded-for"] = clientIp(req.headers["x-forwarded-for"], req.socket.remoteAddress, hops);
    delete req.headers["x-real-ip"];
  }
  return emit.call(this, event, req, ...rest);
};

module.exports = { clientIp };
