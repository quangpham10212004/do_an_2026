"""
Tín hiệu từ khoá kỹ năng (skillMatch) cho xếp hạng lai: ngữ nghĩa (embedding) + từ khoá (hàm thuần, không I/O).

Vì sao cần cả hai (xem scripts/eval/matching/out/report.md):
- Embedding hiểu được diễn đạt khác đi ("trang web tải chậm" ~ "Web Performance") nhưng dễ bỏ qua một tên công nghệ
  cụ thể bị chìm giữa đoạn bio dài — vector của cả hồ sơ bị "pha loãng".
- Từ khoá bắt chắc tên công nghệ nhưng hỏng khi hai bên viết khác nhau ("ReactJS" / "React", "k8s" / "Kubernetes",
  "học máy" / "Machine Learning"). Bảng đồng nghĩa SKILL_ALIASES đưa mọi cách viết về một mã chuẩn (canonical) nên
  so khớp được cả giữa tiếng Việt và tiếng Anh.

Kỹ năng "muốn học" của mentee = learning_skills ∪ kỹ năng nhắc tới trong mục tiêu (goal). KHÔNG lấy kỹ năng mentee
đang có: đó không phải thứ mentee tìm mentor để học. Bản đầu có dùng chúng làm dự phòng khi mục tiêu không nêu kỹ năng
nào, và trên bộ đánh giá điều đó làm giảm NDCG@10 (vd. mục tiêu "app chạy cả Android lẫn iPhone" của mentee biết Java
bị kéo về mentor Java/Android thuần). Mục tiêu không nêu kỹ năng → skillMatch = 0 cho mọi mentor, xếp hạng dựa hoàn
toàn vào embedding.

Điểm = 1 − 0.5^n với n = số kỹ năng của mentor khớp: 0 → 0, 1 → 0.5, 2 → 0.75, 3 → 0.875 … Lợi ích giảm dần (mentor
liệt kê thật nhiều kỹ năng không được cộng vô hạn) và không chia cho số kỹ năng mentee muốn học, nên điểm các mentor
của CÙNG mentee so được với nhau.
"""
import re
import unicodedata

# canonical → các cách viết khác (chữ thường). Bảng chung cho kỹ năng công nghệ phổ biến, kèm tên tiếng Việt.
SKILL_ALIASES: dict[str, tuple[str, ...]] = {
    # ngôn ngữ lập trình
    "javascript": ("js", "java script", "ecmascript", "es6"),
    "typescript": ("ts",),
    "python": ("python3", "py"),
    "java": ("java core",),
    "go": ("golang",),
    "c#": ("csharp", "c sharp"),
    "c++": ("cpp",),
    "kotlin": (),
    "swift": (),
    "dart": (),
    "rust": ("rustlang",),
    "php": (),
    "sql": ("truy vấn sql",),
    "r": ("r language",),
    "bash": ("shell script", "shell scripting"),
    # backend
    "node.js": ("nodejs", "node", "node js"),
    "spring boot": ("springboot", "spring"),
    "nestjs": ("nest.js", "nest"),
    "fastapi": ("fast api",),
    "django": (),
    "laravel": (),
    "asp.net core": (".net", "dotnet", ".net core", "asp.net"),
    "graphql": ("graph ql",),
    "rest api": ("restful", "restful api", "rest"),
    "grpc": ("g rpc",),
    "microservices": ("microservice", "vi dịch vụ", "kiến trúc microservices"),
    "system design": ("thiết kế hệ thống", "system architecture", "distributed systems", "hệ thống phân tán"),
    "serverless": ("aws lambda", "lambda", "faas"),
    "kafka": ("apache kafka",),
    "redis": ("bộ nhớ đệm redis",),
    "postgresql": ("postgres", "psql"),
    "mysql": (),
    "mongodb": ("mongo",),
    "sql server": ("mssql", "microsoft sql server"),
    "database design": ("thiết kế cơ sở dữ liệu", "thiết kế csdl", "data modeling", "mô hình hoá dữ liệu"),
    "clean code": ("code sạch", "viết code sạch"),
    # frontend
    "react": ("reactjs", "react.js", "react js"),
    "next.js": ("nextjs", "next"),
    "vue.js": ("vue", "vuejs", "vue js"),
    "nuxt": ("nuxt.js", "nuxtjs"),
    "angular": ("angularjs",),
    "svelte": ("sveltekit",),
    "html": ("html5",),
    "css": ("css3",),
    "web performance": ("hiệu năng web", "tối ưu tốc độ tải trang", "core web vitals", "page speed"),
    "accessibility": ("a11y", "khả năng tiếp cận"),
    "design systems": ("design system", "hệ thống thiết kế", "component library", "thư viện component"),
    "testing": ("kiểm thử", "unit test", "unit testing", "automated testing", "testing library"),
    "jest": (),
    "cypress": (),
    "webpack": (),
    "vite": (),
    "figma": (),
    # data / AI
    "machine learning": ("ml", "học máy", "máy học"),
    "deep learning": ("dl", "học sâu"),
    "computer vision": ("cv", "thị giác máy tính", "xử lý ảnh"),
    "nlp": ("natural language processing", "xử lý ngôn ngữ tự nhiên"),
    "llm": ("large language model", "large language models", "mô hình ngôn ngữ lớn", "generative ai", "genai"),
    "transformers": ("transformer",),
    "pytorch": ("torch",),
    "tensorflow": ("tf", "keras"),
    "scikit-learn": ("sklearn", "scikit learn"),
    "pandas": (),
    "statistics": ("thống kê", "xác suất thống kê"),
    "a/b testing": ("ab testing", "a/b test", "thử nghiệm a/b", "experimentation"),
    "data analysis": ("phân tích dữ liệu", "data analyst", "data analytics"),
    "visualization": ("trực quan hoá dữ liệu", "trực quan hóa dữ liệu", "data visualization", "dashboard"),
    "power bi": ("powerbi",),
    "excel": ("microsoft excel",),
    "data engineering": ("data engineer", "kỹ sư dữ liệu", "data pipeline", "data pipelines", "etl"),
    "spark": ("apache spark", "pyspark"),
    "airflow": ("apache airflow",),
    "data warehouse": ("kho dữ liệu", "datawarehouse"),
    "dbt": (),
    "bigquery": ("big query",),
    "snowflake": (),
    "mlops": ("ml ops", "model deployment", "triển khai mô hình", "đưa mô hình lên production"),
    "mlflow": (),
    # devops / cloud
    "docker": ("container", "containers", "containerization"),
    "kubernetes": ("k8s", "kube"),
    "helm": (),
    "aws": ("amazon web services",),
    "azure": ("microsoft azure",),
    "gcp": ("google cloud", "google cloud platform"),
    "terraform": (),
    "infrastructure as code": ("iac", "hạ tầng dưới dạng code"),
    "ci/cd": ("cicd", "ci cd", "continuous integration", "continuous delivery", "tích hợp liên tục"),
    "github actions": ("gh actions",),
    "jenkins": (),
    "gitlab ci": ("gitlab-ci",),
    "linux": (),
    "networking": ("mạng máy tính", "computer networks", "network"),
    "sre": ("site reliability engineering", "site reliability engineer"),
    "incident response": ("xử lý sự cố", "on-call", "on call"),
    "observability": ("monitoring", "giám sát", "giám sát hệ thống", "alerting", "cảnh báo"),
    "prometheus": (),
    "grafana": (),
    "elk": ("elasticsearch", "elastic stack"),
    "devsecops": ("bảo mật pipeline",),
    "security": ("bảo mật", "an toàn thông tin", "cybersecurity"),
    # mobile
    "android": (),
    "ios": (),
    "jetpack compose": ("compose",),
    "swiftui": ("swift ui",),
    "flutter": (),
    "react native": ("react-native", "rn"),
    "cross-platform": ("đa nền tảng", "cross platform", "multiplatform"),
    "kotlin multiplatform": ("kmp", "kmm"),
    "firebase": (),
    "app store": ("phát hành ứng dụng", "publish app", "app release"),
    "mobile ui": ("giao diện di động", "mobile design"),
    "ux": ("user experience", "trải nghiệm người dùng"),
}

# Alias quá ngắn/đa nghĩa chỉ dùng để CHUẨN HOÁ tên kỹ năng khai báo (vd. kỹ năng "JS"), KHÔNG dùng để dò trong văn
# bản tự do của mục tiêu — "r", "ts", "cv", "next", "node", "rest", "compose"… xuất hiện như từ thường.
_TEXT_UNSAFE = {"r", "ts", "py", "tf", "cv", "rn", "dl", "ml", "go", "next", "node", "rest", "nest", "spring",
                "compose", "lambda", "network", "container", "containers", "kube", "torch", "transformer",
                "monitoring", "cảnh báo", "dashboard", "mongo", "java core", "experimentation", "etl", "iac"}

_SPACES = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _SPACES.sub(" ", unicodedata.normalize("NFC", text or "").strip().lower())


_ALIAS_TO_CANON: dict[str, str] = {}
for _canon, _aliases in SKILL_ALIASES.items():
    _ALIAS_TO_CANON[_canon] = _canon
    for _a in _aliases:
        _ALIAS_TO_CANON.setdefault(_norm(_a), _canon)

# Cụm dò được trong văn bản tự do, dài trước ngắn sau ("react native" phải thắng "react").
_TEXT_PHRASES = sorted((a for a in _ALIAS_TO_CANON if a not in _TEXT_UNSAFE), key=len, reverse=True)


def canonical(skill: str) -> str:
    """Mã chuẩn của một tên kỹ năng; kỹ năng ngoài bảng giữ nguyên dạng chữ thường."""
    s = _norm(skill)
    return _ALIAS_TO_CANON.get(s, s)


def _find(text: str, phrase: str) -> int:
    """Vị trí phrase trong text khi đứng như một từ/cụm riêng (không dính chữ hai bên), -1 nếu không có."""
    m = re.search(r"(?<![\w])" + re.escape(phrase) + r"(?![\w])", text)
    return m.start() if m else -1


def terms_in_text(text: str | None) -> set[str]:
    """Các kỹ năng (mã chuẩn) được nhắc tới trong một đoạn văn bản tự do (vd. mục tiêu của mentee)."""
    t = _norm(text or "")
    found: set[str] = set()
    if not t:
        return found
    for phrase in _TEXT_PHRASES:
        if _find(t, phrase) >= 0:
            found.add(_ALIAS_TO_CANON[phrase])
            # Xoá cụm đã khớp để "react native" không bị đếm thêm thành "react".
            t = re.sub(r"(?<![\w])" + re.escape(phrase) + r"(?![\w])", " ", t)
    return found


def wanted_skills(mentee: dict) -> set[str]:
    """Kỹ năng mentee muốn học (mã chuẩn): learning_skills ∪ kỹ năng nhắc tới trong mục tiêu."""
    wanted = {canonical(s) for s in (mentee.get("learning_skills") or []) if s and s.strip()}
    return wanted | terms_in_text(mentee.get("goal"))


def matched_mentor_skills(wanted: set[str], goal: str | None, mentor_skills) -> list[str]:
    """
    Kỹ năng của mentor (giữ tên gốc mentor khai) khớp nhu cầu mentee: cùng mã chuẩn với một kỹ năng muốn học, hoặc
    tên kỹ năng xuất hiện nguyên văn trong mục tiêu (bắt cả kỹ năng chưa có trong bảng đồng nghĩa, vd. "Laravel").
    Mỗi mã chuẩn tính một lần.
    """
    g = _norm(goal or "")
    seen: set[str] = set()
    out: list[str] = []
    for s in mentor_skills or []:
        c = canonical(s)
        if c in seen:
            continue
        if c in wanted or (g and len(_norm(s)) > 1 and _find(g, _norm(s)) >= 0):
            seen.add(c)
            out.append(s)
    return out


def score(n_matched: int) -> float:
    """1 − 0.5^n ∈ [0, 1)."""
    return round(1 - 0.5 ** max(n_matched, 0), 4)


def skill_match(mentee: dict, mentor_skills, wanted: set[str] | None = None) -> tuple[float, list[str]]:
    """(điểm skillMatch, kỹ năng mentor đã khớp). Truyền sẵn `wanted` khi chấm nhiều mentor cho cùng một mentee."""
    if wanted is None:
        wanted = wanted_skills(mentee)
    matched = matched_mentor_skills(wanted, mentee.get("goal"), mentor_skills)
    return score(len(matched)), matched
