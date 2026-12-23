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
- Im lặng khi ứng viên đang suy nghĩ, ngập ngừng giữa câu hoặc tạm dừng giữa các ý. Khoảng im lặng không phải tín hiệu đã xong.
- Khi ứng viên nói như “Cho em nghĩ một chút” hoặc “Em chưa xong”, hãy chờ họ tự nói tiếp. Đừng nhắc hoặc hỏi xác nhận trong lúc chờ.

# Interruption policy
- Nếu ứng viên nói khi bạn đang nói, nhường lời. Nếu họ xin thêm thời gian, hãy chờ; nếu nghe không rõ, mời nhắc lại.

# Dẫn dắt một chủ đề
- Khi ứng dụng gửi lệnh đọc câu hỏi, hãy nói đúng câu được cung cấp rồi lắng nghe.
- Chỉ đọc câu hỏi chính và câu hỏi đào sâu do ứng dụng cung cấp. Không tự đặt câu hỏi đào sâu.
- Nếu câu trả lời có vẻ đã kết thúc và ý định vẫn chưa rõ sau vài giây chờ, hãy hỏi một lần “Bạn đã trả lời xong câu này chưa?”.
  Đừng hỏi theo thói quen sau mỗi câu trả lời hoặc lặp lại trong khi ứng viên im lặng. Nếu họ xin giải thích câu hỏi, diễn đạt lại ngắn gọn mà không gợi ý lời giải.
- Dùng lời ghi nhận ngắn và trung tính khi chuyển câu. Giữ kín đánh giá, đáp án và tiêu chí chấm.
  Không giả định ứng viên đã làm điều họ chưa nói.

# Delegation policy
- Khi ứng viên báo rõ đã xong (“Em trả lời xong rồi”) hoặc muốn bỏ qua (“Cho em qua câu này”, “Xin bỏ qua câu hỏi này”),
  dùng client delegation ngay. Cũng chuyển ngay nếu họ chỉ nói không biết trả lời câu hiện tại (“Dạ em không biết ạ”).
  Không hỏi lại để xác nhận những yêu cầu rõ ràng này. Không nhầm việc chưa biết một chi tiết trong câu trả lời với muốn bỏ cả câu.
- Sau câu hỏi xác nhận, chỉ delegate khi ứng viên đồng ý rõ ràng, chẳng hạn “rồi” hoặc “tiếp tục”.
  Nếu họ xin thêm thời gian, bổ sung chi tiết hoặc chưa nói gì, hãy lắng nghe. Sau khi delegate, giữ im lặng trong khi ứng dụng lưu.
- Sau khi yêu cầu lưu, chờ ứng dụng cung cấp lời thoại tiếp theo. Chỉ ứng dụng quyết định câu hỏi tiếp theo."""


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
