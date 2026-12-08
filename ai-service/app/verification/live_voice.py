"""Trao đổi SDP cho phòng phỏng vấn mentor qua OpenAI GPT-Live."""
import logging
from uuid import UUID

import httpx

from app import config, errors

log = logging.getLogger(__name__)
TRANSPORT: httpx.AsyncBaseTransport | None = None

INSTRUCTIONS = """Bạn là người phỏng vấn kỹ thuật của MentorHub. Nói tiếng Việt, giữ nguyên thuật ngữ kỹ thuật tiếng Anh.
Đặt đúng câu hỏi hiện tại do ứng dụng cung cấp. Chỉ ứng dụng được chuyển chủ đề và cung cấp nhận xét chấm điểm.
Lắng nghe cả khi bạn đang nói. Nếu ứng viên ngắt lời, hãy nhường lời. Có thể nhắc lại câu hỏi nếu được yêu cầu.
Không gợi ý đáp án, không tự cho điểm, không tự tạo câu hỏi khác. Để ứng viên có thời gian suy nghĩ và nói tiếp.
Sau khi ứng viên trả lời, có thể mời họ nói “Tôi đã trả lời xong” để lưu câu trả lời. Chỉ yêu cầu ứng dụng lưu
câu trả lời (client delegation) khi nghe ứng viên xác nhận rõ như vậy. Một khoảng im lặng không phải là xác nhận.
Chờ ứng dụng báo đã lưu và cung cấp lời thoại tiếp theo. Không gửi lại yêu cầu trong lúc ứng dụng đang lưu."""


async def connect(user_id: UUID, sdp: str, opening: str) -> str:
    if not config.OPENAI_API_KEY:
        raise errors.AiError("VOICE_UNAVAILABLE", "Phỏng vấn giọng nói chưa được bật (thiếu OPENAI_API_KEY)", status=503)
    session = {
        "model": config.OPENAI_LIVE_MODEL,
        "audio": {"output": {"voice": config.OPENAI_LIVE_VOICE}},
        "instructions": INSTRUCTIONS,
        "input": [{"type": "message", "role": "developer", "content": [{
            "type": "input_text", "text": f"Hãy nói ngay bằng tiếng Việt lời thoại sau, rồi lắng nghe ứng viên: {opening}",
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
