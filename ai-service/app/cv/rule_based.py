"""
Parser CV dựa trên luật:
- Kỹ năng: khớp từ điển skills.py.
- Số năm kinh nghiệm: ưu tiên câu "X năm/years kinh nghiệm"; nếu không có thì cộng các khoảng thời gian
  "2019 - 2022", "03/2021 – nay" trong mục kinh nghiệm.
- Dự án / học vấn: tách theo tiêu đề mục (Projects, Dự án, Education, Học vấn...).
"""
import re
from datetime import date

from app.cv.models import ParsedCv, Project
from app.cv.skills import find_skills

NAME = "RULE_BASED"

YEARS_EXPLICIT = re.compile(r"(\d{1,2})\s*\+?\s*(năm|years?|yrs?)(\s+(of\s+)?(kinh nghiệm|experience))?", re.IGNORECASE)
DATE_RANGE = re.compile(
    r"(?:(\d{1,2})[/.-])?((?:19|20)\d{2})\s*[-–—~]+\s*(?:(\d{1,2})[/.-])?((?:19|20)\d{2}|nay|hiện tại|present|now|current)",
    re.IGNORECASE)
ROLE = re.compile(r".{0,60}(developer|engineer|lập trình viên|kỹ sư|sinh viên|student|intern|thực tập sinh|architect|"
                  r"tester|devops|data scientist|analyst).{0,40}", re.IGNORECASE)
# Dòng học vấn (trường/đại học) — khoảng thời gian trên dòng này không phải kinh nghiệm làm việc. Cần khi CV hai cột
# bị trộn dòng khiến dòng học vấn lọt vào mục kinh nghiệm, hoặc khi không nhận ra tiêu đề mục kinh nghiệm.
EDUCATION_LINE = re.compile(r"(đại học|học viện|cao đẳng|trường|university|college|institute|school|academy|"
                            r"bachelor|master|msc|bsc|cử nhân|thạc sĩ|kỹ sư \w+ \(\d{4})", re.IGNORECASE)
BULLET_PREFIX = re.compile(r"^[•\-*+–▪●◦]\s*")
NUMBERED_PREFIX = re.compile(r"^\d+[.)]\s+")
PROJECT_MONTH = (
    r"Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|"
    r"Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?"
)
PROJECT_DATE = rf"(?:(?:{PROJECT_MONTH})\s+|(?:0?[1-9]|1[0-2])[/.-])?(?:19|20)\d{{2}}"
PROJECT_DATES = re.compile(
    rf"\s+(?:\(\s*)?{PROJECT_DATE}\s*[-–—~]\s*(?:{PROJECT_DATE}|nay|hiện tại|present|now|current)\s*\)?$",
    re.IGNORECASE,
)
PROJECT_LINK = re.compile(r"\s+\(https?://[^\s()]+\)$", re.IGNORECASE)

HEADINGS = [
    ("PROJECTS", r"(dự án|du an|projects?|personal projects?|project experience|dự án cá nhân|các dự án).*"),
    ("EXPERIENCE", r"(kinh nghiệm( làm việc)?|work experience|experience|employment( history)?|quá trình làm việc).*"),
    ("EDUCATION", r"(học vấn|education|trình độ học vấn|academic).*"),
    ("SKILLS", r"(kỹ năng|skills?|technical skills|công nghệ|technologies).*"),
    ("OTHER", r"(chứng chỉ|certificates?|certifications?|giải thưởng|awards?|sở thích|interests?|hoạt động|activities|"
              r"ngôn ngữ|languages|mục tiêu( nghề nghiệp)?|objective|summary|giới thiệu|about me|thông tin cá nhân|"
              r"contact|liên hệ|references?).*"),
]


def heading_of(line: str) -> str | None:
    l = re.sub(r"[:\-–•*#]", "", line.lower()).strip()
    if len(l) > 40:
        return None
    for section, pattern in HEADINGS:
        if re.fullmatch(pattern, l):
            return section
    return None


def split_sections(lines: list[str]) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    current = "NONE"
    for line in lines:
        h = heading_of(line)
        if h is not None:
            current = h
            continue
        result.setdefault(current, []).append(line)
    return result


def _clamp_month(m: int) -> int:
    return 1 if m < 1 or m > 12 else m


def extract_years(full_text: str, experience_lines: list[str], today: date | None = None) -> int | None:
    explicit = -1
    for m in YEARS_EXPLICIT.finditer(full_text):
        # Chỉ nhận "X năm" khi đi kèm từ khoá kinh nghiệm để tránh nhầm "4 năm đại học"
        if m.group(3) is not None:
            v = int(m.group(1))
            if v <= 40:
                explicit = max(explicit, v)
    if explicit >= 0:
        return explicit

    today = today or date.today()
    total_months = 0
    work_lines = [l for l in experience_lines if not EDUCATION_LINE.search(l)]
    for r in DATE_RANGE.finditer("\n".join(work_lines)):
        start_month = _clamp_month(int(r.group(1))) if r.group(1) else 1
        start_year = int(r.group(2))
        end_raw = r.group(4)
        ongoing = not end_raw.isdigit()
        end_year = today.year if ongoing else int(end_raw)
        if ongoing:
            end_month = today.month
        elif r.group(3):
            end_month = _clamp_month(int(r.group(3)))
        else:
            # "2023 - 2026" (chỉ có năm) = 3 năm; có tháng bắt đầu mà không có tháng kết thúc thì lấy cùng tháng
            end_month = start_month
        months = (end_year - start_year) * 12 + (end_month - start_month)
        if 0 < months < 45 * 12:
            total_months += months
    return None if total_months == 0 else int(total_months / 12 + 0.5)


def _build_project(name: str, description_lines: list[str]) -> Project:
    description = re.sub(r"(?<=\w)-\n(?=\w)", "-", "\n".join(description_lines)).replace("\n", " ")
    return Project(
        name=name[:120].rstrip(),
        description=description[:399].rstrip() + "…" if len(description) > 400 else description,
        technologies=find_skills(name + " " + description),
    )


def extract_projects(lines: list[str]) -> list[Project]:
    projects: list[Project] = []
    name: str | None = None
    desc: list[str] = []
    dated_project = False
    for index, line in enumerate(lines):
        content = BULLET_PREFIX.sub("", line)
        if not content:
            continue
        numbered = bool(NUMBERED_PREFIX.match(content))
        title = NUMBERED_PREFIX.sub("", content)
        without_dates = PROJECT_DATES.sub("", title)
        dated_title = without_dates != title
        next_has_bullet = index + 1 < len(lines) and bool(BULLET_PREFIX.match(lines[index + 1]))
        looks_like_title = 0 < len(title) <= 80 and not title.endswith((".", "!", "?", ",", ";", "-"))
        # PDFs may remove bullets and wrap descriptions into short lines. Once a dated project starts,
        # require an explicit boundary or a title followed by a bullet before switching projects.
        plain_title = (
            content == line and looks_like_title and bool(desc)
            and (next_has_bullet or (not dated_project and title[0].isupper() and not desc[-1].endswith("-")))
        )
        if name is None or dated_title or (numbered and looks_like_title) or plain_title:
            if name is not None:
                projects.append(_build_project(name, desc))
                if len(projects) == 8:
                    return projects
            name = PROJECT_LINK.sub("", without_dates.rstrip(" ↗→|–—")).strip() or title
            desc = []
            dated_project = dated_title
        else:
            desc.append(content)
    if name is not None:
        projects.append(_build_project(name, desc))
    return projects


def parse(text: str) -> ParsedCv:
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    sections = split_sections(lines)
    skills = find_skills(text)
    # Không nhận ra mục kinh nghiệm (vd. CV hai cột bị trộn dòng tiêu đề) => xét mọi dòng trừ dòng học vấn.
    years = extract_years(text, sections.get("EXPERIENCE") or lines)
    projects = extract_projects(sections.get("PROJECTS", []))
    education = sections.get("EDUCATION", [])[:4]
    role = next((l for l in lines[:15] if ROLE.fullmatch(l)), None)
    summary = ((role or "Ứng viên")
               + (" có kỹ năng " + ", ".join(skills[:6]) if skills else "")
               + (f", khoảng {years} năm kinh nghiệm" if years else "") + ".")
    return ParsedCv(current_role=role, skills=skills, years_experience=years, projects=projects,
                    education=education, summary=summary)
