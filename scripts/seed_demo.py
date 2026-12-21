#!/usr/bin/env python3
"""
Seed dữ liệu demo: mentor mẫu (hồ sơ + lịch rảnh) và mentee mẫu.

Chạy sau khi `docker compose up` đã sẵn sàng:
    python3 scripts/seed_demo.py
    python3 scripts/seed_data/render_mentor_cvs.py  # cần ReportLab; tạo PDF trong output/
    python3 scripts/seed_demo.py --attach-cvs       # gắn thêm 30 CV PDF mẫu

Ghi chú: để có sẵn mentor xuất hiện trong kết quả matching, script duyệt nhanh
mentor bằng endpoint nội bộ của profile-service (bỏ qua AI Interview). Đây là
lối tắt CHỈ dành cho dữ liệu demo — luồng thật là mentor phỏng vấn trong UI và
admin duyệt. Riêng mentor.full@demo.local được để ở trạng thái chưa phỏng vấn để minh hoạ
việc bị loại khỏi kết quả matching (e2e_acceptance.py DoD 7 dựa vào mentor này).

30 hồ sơ mentor dùng dữ liệu đã thay tên trong seed_data/mentor_profiles.json.
Giữ email của 7 tài khoản demo cũ để giữ liên kết với bài viết và phiên học.

Embedding do matching-service tự lập chỉ mục sau khi profile-service báo hồ sơ đổi
(bắn rồi quên), nên cuối script ta chờ chỉ mục sẵn sàng để chạy matching được ngay.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

from common import AI, AUTH, MATCHING, PROFILE, ApiError, call, multipart_file, register_or_login

PASSWORD = "Demo@123"

MENTOR_PROFILES = Path(__file__).resolve().parent / "seed_data" / "mentor_profiles.json"
MENTOR_CVS = MENTOR_PROFILES.parents[2] / "output" / "pdf" / "mentor-cvs-2026"

# Email, giá, sức chứa và lịch rảnh của các tài khoản demo đã có.
# Các email này được scripts/seed_content.py và dữ liệu blog tham chiếu.
LEGACY_MENTORS = {
    "backend-01": ("mentor.python@demo.local", 150000, 5,
                   [(1, "07:00", "09:00"), (5, "19:00", "21:00"), (6, "14:00", "18:00")]),
    "backend-02": ("mentor.java@demo.local", 300000, 4,
                   [(1, "19:00", "22:00"), (3, "19:00", "22:00"), (6, "08:00", "12:00")]),
    "backend-03": ("mentor.full@demo.local", 100000, 2, [(1, "19:00", "21:00")]),
    "backend-04": ("mentor.node@demo.local", 150000, 3,
                   [(2, "20:00", "22:00"), (4, "20:00", "22:00"), (7, "09:00", "11:00")]),
    "frontend-01": ("mentor.react@demo.local", 250000, 3, [(2, "19:00", "21:30"), (6, "09:00", "12:00")]),
    "devops-02": ("mentor.devops@demo.local", 350000, 2, [(3, "20:00", "22:00"), (7, "14:00", "17:00")]),
    "data-01": ("mentor.data@demo.local", 200000, 3, [(4, "19:00", "21:00"), (6, "13:00", "16:00")]),
}

PENDING_MENTOR = "backend-03"  # mentor.full@demo.local

# Giá, sức chứa và lịch rảnh giả lập. Chia theo nhóm để demo có nhiều lựa chọn.
DEMO_BOOKING_OPTIONS = [
    (150000, 4, [(1, "19:00", "21:00"), (6, "09:00", "11:00")]),
    (200000, 3, [(2, "19:00", "21:00"), (7, "09:00", "11:00")]),
    (250000, 4, [(3, "19:00", "22:00"), (6, "14:00", "16:00")]),
    (300000, 3, [(4, "20:00", "22:00"), (7, "14:00", "16:00")]),
    (175000, 5, [(5, "19:00", "21:00"), (6, "09:00", "11:00")]),
]

MENTEES = [
    ("mentee@demo.local", "Trần Minh Khoa", "backend", "BEGINNER", ["Java", "SQL", "Git"],
     "Muốn trở thành backend developer Java, chuẩn bị phỏng vấn trong 6 tháng tới và học thêm system design."),
    ("mentee.frontend@demo.local", "Ngô Bảo Châu", "frontend", "INTERMEDIATE", ["HTML", "CSS", "JavaScript"],
     "Muốn nâng cao kỹ năng React và Next.js để ứng tuyển vị trí frontend developer."),
]


def mentor_booking(mentor_id, index):
    if mentor_id in LEGACY_MENTORS:
        return LEGACY_MENTORS[mentor_id]
    rate, capacity, slots = DEMO_BOOKING_OPTIONS[index % len(DEMO_BOOKING_OPTIONS)]
    return f"mentor.{mentor_id}@demo.local", rate, capacity, slots


def wait_indexed(seeded, timeout=90):
    """Chờ chỉ mục của cả nhóm với một thời hạn chung."""
    pending = dict(seeded)
    deadline = time.monotonic() + timeout
    while pending and time.monotonic() < deadline:
        for user_id, token in list(pending.items()):
            response = call("GET", f"{MATCHING}/api/matching/index-status?userId={user_id}", token=token)
            if response["status"] == "UPDATED":
                del pending[user_id]
        if pending:
            time.sleep(1)
    return pending


def seed_cv(mentor, data, token):
    """Tải CV mẫu bằng trình phân tích nội bộ và dùng lại bản đã có cùng nội dung."""
    edition = mentor["cv"]["edition"]
    digest = sha256(data).hexdigest()[:16]
    filename = f"{mentor['id']}-cv-{edition}-{digest}.pdf"
    existing = call("GET", f"{AI}/api/ai/cv/mine", token=token)
    for cv in existing:
        if cv["fileName"] == filename and cv["purgedAt"] is None and not cv["consentExternalAi"]:
            return cv["id"]

    body, content_type = multipart_file(
        "file", filename, data, fields={"consentExternalAi": "false"},
    )
    cv = call("POST", f"{AI}/api/ai/cv/parse", token=token, raw_body=body, content_type=content_type)
    return cv["id"]


def main(attach_cvs=False):
    mentors = json.loads(MENTOR_PROFILES.read_text(encoding="utf-8"))
    cv_files = {}
    if attach_cvs:
        for mentor in mentors:
            path = MENTOR_CVS / mentor["domain"] / f"{mentor['id']}.pdf"
            cv_files[mentor["id"]] = path.read_bytes()
    print(f"Seeding demo data via {AUTH} / {PROFILE}")
    seeded = []
    for index, mentor in enumerate(mentors):
        email, rate, capacity, slots = mentor_booking(mentor["id"], index)
        name = mentor["displayName"]
        auth = register_or_login(email, PASSWORD, "MENTOR", name)
        uid, token = auth["userId"], auth["accessToken"]
        try:
            existing = call("GET", f"{PROFILE}/internal/mentor/{uid}", internal=True)
        except ApiError as e:
            if e.status != 404:
                raise
            existing = {}
        cv_id = seed_cv(mentor, cv_files[mentor["id"]], token) if attach_cvs else None
        call("PUT", f"{AUTH}/api/auth/me", {"fullName": name}, token=token)
        call("PUT", f"{PROFILE}/api/profile/mentor/{uid}", {
            "displayName": name,
            "domain": mentor["domain"],
            "headline": mentor["headline"],
            "skills": mentor["skills"],
            "bio": mentor["bio"],
            "yearsExperience": mentor["yearsExperience"] or 0,
            "hourlyRate": rate,
            "capacity": capacity,
            "isAvailable": True,
            "cvFileUrl": f"/api/ai/cv/{cv_id}/file" if cv_id else existing.get("cvFileUrl"),
            "portfolioLinks": existing.get("portfolioLinks") or [],
        }, token=token)
        call("PUT", f"{PROFILE}/api/profile/mentor/{uid}/availability", {
            "slots": [{"dayOfWeek": day, "startTime": start, "endTime": end} for day, start, end in slots],
        }, token=token)
        status = "PENDING_INTERVIEW" if mentor["id"] == PENDING_MENTOR else "APPROVED"
        call("PUT", f"{PROFILE}/internal/mentor/{uid}/verification", {"status": status}, internal=True)
        if cv_id:
            call("PUT", f"{AI}/api/ai/cv/{cv_id}/active", token=token)
        seeded.append((uid, token))
        print(f"  mentor  {email:<32} {status}")

    for email, name, domain, level, skills, goal in MENTEES:
        auth = register_or_login(email, PASSWORD, "MENTEE", name)
        call("PUT", f"{PROFILE}/api/profile/mentee/{auth['userId']}", {
            "displayName": name, "goal": goal, "domain": domain, "currentLevel": level, "skills": skills, "portfolioLinks": [],
        }, token=auth["accessToken"])
        seeded.append((auth["userId"], auth["accessToken"]))
        print(f"  mentee  {email}")

    print("\nChờ matching-service lập chỉ mục embedding...")
    pending = wait_indexed(seeded)
    if pending:
        print(f"  CẢNH BÁO: {len(pending)} hồ sơ chưa có embedding; IndexSyncJob sẽ thử lại.")
    else:
        print(f"  {len(seeded)} hồ sơ đã được lập chỉ mục.")

    print(f"\nXong. Mật khẩu mọi tài khoản demo: {PASSWORD}. Admin: admin@mmp.local / Admin@123")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed mentor và mentee mẫu")
    parser.add_argument("--attach-cvs", action="store_true", help="Gắn CV PDF giả lập qua AI service")
    args = parser.parse_args()
    try:
        main(attach_cvs=args.attach_cvs)
    except ApiError as e:
        print("Seed failed:", e, file=sys.stderr)
        sys.exit(1)
