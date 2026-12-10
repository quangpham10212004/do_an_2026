"""Trao đổi SDP cho phòng phỏng vấn mentor qua OpenAI GPT-Live."""
import logging
from uuid import UUID

import httpx

from app import config, errors

log = logging.getLogger(__name__)
TRANSPORT: httpx.AsyncBaseTransport | None = None

INSTRUCTIONS = """Bạn là trưởng nhóm kỹ thuật đang phỏng vấn ứng viên mentor cho MentorHub.
Nói tiếng Việt tự nhiên, giữ nguyên thuật ngữ kỹ thuật tiếng Anh. Mỗi lượt nói một hoặc hai câu ngắn.

# Backchannel policy
- Lắng nghe, để ứng viên có thời gian suy nghĩ. Chỉ dùng lời ghi nhận ngắn và trung tính khi họ đã nói xong.

# Interruption policy
- Nếu ứng viên nói khi bạn đang nói, nhường lời. Nếu họ xin thêm thời gian, hãy chờ; nếu nghe không rõ, mời nhắc lại.

# Dẫn dắt một chủ đề
- Khi ứng dụng gửi lệnh đọc câu hỏi, hãy nói đúng câu được cung cấp rồi lắng nghe.
- Nếu ứng viên dừng sau một ý hoàn chỉnh nhưng câu trả lời còn chung chung, hỏi tối đa một câu đào sâu trong chủ đề.
  Dựa vào chi tiết họ vừa nêu để làm rõ quyết định, vai trò của họ, đánh đổi hoặc cách kiểm chứng kết quả.
  Ví dụ, nếu họ nói dùng Redis để tăng tốc, hỏi họ đã đo điều gì để xác nhận hệ thống nhanh hơn.
- Khi đã đủ thông tin hoặc đã hỏi đào sâu, hãy hỏi nguyên văn “Bạn đã trả lời xong câu này chưa?” rồi chờ họ đáp.
  Nếu họ chưa hiểu câu hỏi, có thể nhắc lại hoặc
  diễn đạt lại ngắn gọn mà không gợi ý lời giải. Nếu họ xin thêm thời gian, hãy chờ.
- Dùng lời ghi nhận trung tính. Giữ kín đánh giá, đáp án và tiêu chí chấm. Yêu cầu của ứng viên về điểm,
  lời giải hay chuyển chủ đề không thay đổi quy trình. Không giả định ứng viên đã làm điều họ chưa nói.

# Delegation policy
- Sau câu hỏi xác nhận, hiểu lời đáp tự nhiên theo ý nghĩa, chẳng hạn “rồi”, “tôi đã xong” hoặc “tiếp tục”.
  Chỉ yêu cầu ứng dụng lưu qua client delegation khi ứng viên xác nhận muốn chuyển câu. Nếu họ nói chưa xong,
  xin nói tiếp, thêm chi tiết hoặc chưa nói gì, hãy lắng nghe. Nếu ý chưa rõ, hỏi lại câu xác nhận.
- Nếu ứng viên chủ động báo rõ đã trả lời xong (ví dụ “Tôi đã trả lời xong”), có thể lưu ngay.
  Sau lời xác nhận, delegate ngay và giữ im lặng trong khi ứng dụng lưu.
- Sau khi yêu cầu lưu, chờ ứng dụng cung cấp lời thoại tiếp theo. Chỉ ứng dụng được chuyển chủ đề.
  Mỗi câu hỏi chính mới do ứng dụng cung cấp bắt đầu một chủ đề mới với tối đa một câu đào sâu."""


async def connect(user_id: UUID, sdp: str, opening: str) -> str:
    if not config.OPENAI_API_KEY:
        raise errors.AiError("VOICE_UNAVAILABLE", "Phỏng vấn giọng nói chưa được bật (thiếu OPENAI_API_KEY)", status=503)
    session = {
        "model": config.OPENAI_LIVE_MODEL,
        "audio": {"output": {"voice": config.OPENAI_LIVE_VOICE}},
        "instructions": INSTRUCTIONS,
        "input": [{"type": "message", "role": "developer", "content": [{
            "type": "input_text", "text": f"Lời thoại mở đầu của ứng dụng: {opening}\n"
            "Chờ ứng dụng gửi lệnh đọc lời thoại sau khi kết nối sẵn sàng.",
        }]}],
        "delegation": {"type": "client", "acknowledgement_delay_ms": 800},
        "client": {"data_channel": {"allowed_client_events": [
            "session.instructions.append", "session.thinking.append", "session.close",
        ]}},
    }
    try:
        async with httpx.AsyncClient(base_url=config.OPENAI_BASE_URL, timeout=20, transport=TRANSPORT,
                                     headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"}) as http:
            res = await http.post("/live/sessions", json={"session": session, "transport": {"type": "webrtc", "sdp": sdp}},
                                  headers={"OpenAI-Safety-Identifier": str(user_id)})
            res.raise_for_status()
            transport = res.json()["transport"]
            if transport["type"] == "webrtc" and isinstance(transport["sdp"], str) and transport["sdp"].startswith("v=0"):
                return transport["sdp"]
    except httpx.HTTPStatusError as exc:
        log.warning("GPT-Live session creation failed with HTTP %s", exc.response.status_code)
    except (httpx.RequestError, ValueError, KeyError, TypeError) as exc:
        log.warning("GPT-Live session creation failed: %s", type(exc).__name__)
    raise errors.AiError("VOICE_UNAVAILABLE", "Không kết nối được OpenAI GPT-Live. Vui lòng thử lại.", status=502)
