"""
US-26 (PRD-AIM-1, PRD-AIM-3) — bộ dữ liệu đánh giá AI Matching.

Pool mentor RIÊNG cho đánh giá (seed_demo.py chỉ có 6 mentor đã duyệt — quá ít để đo NDCG@10): 79 mentor ở 5
lĩnh vực (15–17 mentor mỗi lĩnh vực). Bộ gốc 37 mentor có ≤ 10 mentor/lĩnh vực nên top-10 luôn là toàn bộ pool và
mọi biến thể chỉ hoán vị cùng một tập; bộ mở rộng thêm 42 mentor GÂY NHIỄU (bản sao kém, mentor mới, mồi từ khoá,
mồi chung chung — xem chú thích ở MENTORS) để top-10 là một phép CHỌN thật. capture.py ghi MỌI cặp cùng lĩnh vực
(không chỉ top-10) nên mọi biến thể đều được chấm trên cặp đã có nhãn.

56 mentee: 30 mentee tập gốc (`literal` — mục tiêu nêu nguyên văn tên kỹ năng; 17 tiếng Việt, 13 tiếng Anh) và 26
mentee tập khó (HARD_MENTEES: synonym / paraphrase / crosslang); đủ 3 trình độ; có/không có sở thích lịch học.

`strong` / `partial` của mỗi mentee là nhãn NHÁP do người viết bộ dữ liệu chấm theo nội dung (mentor có giúp
được đúng mục tiêu không), KHÔNG xét giá, rating hay lịch: 2 = rất phù hợp, 1 = phù hợp một phần, 0 = không phù
hợp (cùng lĩnh vực nhưng khác chuyên môn). Đây chỉ là draft_label — số liệu là TẠM THỜI (PROVISIONAL) cho tới khi
2 thành viên nhóm chấm rater1/rater2.
"""

# key, tên, lĩnh vực, kỹ năng, số năm, bio, giá/giờ, rating, số lượt đánh giá, lịch rảnh [(thứ, bắt đầu, kết thúc)]
MENTORS = [
    # ---------------- backend (10)
    ("b1", "Nguyễn Hoàng Long", "backend", ["Java", "Spring Boot", "Microservices", "Kafka", "PostgreSQL"], 9,
     "Senior backend engineer 9 năm xây dựng hệ thống thanh toán bằng Java Spring Boot và microservices. Hướng dẫn "
     "thiết kế API, Kafka và chuẩn bị phỏng vấn backend.", 300000, 4.8, 20, [(1, "19:00", "22:00"), (3, "19:00", "22:00")]),
    ("b2", "Trần Thu Hà", "backend", ["Node.js", "TypeScript", "NestJS", "MongoDB", "REST API"], 5,
     "Backend developer chuyên Node.js, TypeScript và NestJS, từng làm startup thương mại điện tử. Hỗ trợ người mới "
     "xây dựng REST API và triển khai lên cloud.", 150000, 4.5, 12, [(2, "20:00", "22:00"), (4, "20:00", "22:00")]),
    ("b3", "Lê Quốc Bảo", "backend", ["Python", "FastAPI", "Django", "PostgreSQL", "Redis"], 6,
     "Python backend engineer building high-performance APIs with FastAPI and Django. I mentor on clean code, testing "
     "and PostgreSQL query tuning.", 0, 4.2, 8, [(1, "07:00", "09:00"), (6, "14:00", "18:00")]),
    ("b4", "Hoàng Gia Huy", "backend", ["Go", "gRPC", "Distributed Systems", "Redis", "Kubernetes"], 7,
     "Go engineer working on distributed systems: gRPC services, caching with Redis, consistency and scaling. Happy to "
     "review designs of microservices.", 280000, 4.9, 30, [(2, "19:00", "21:00"), (5, "19:00", "21:00")]),
    ("b5", "Phan Thị Mai", "backend", ["C#", ".NET", "ASP.NET Core", "SQL Server", "Entity Framework"], 10,
     "10 năm phát triển ứng dụng doanh nghiệp bằng C# và ASP.NET Core, SQL Server. Hướng dẫn chuyển sang .NET và kiến "
     "trúc ứng dụng lớn.", 250000, 4.0, 5, [(6, "08:00", "12:00"), (7, "08:00", "12:00")]),
    ("b6", "Đặng Văn Tùng", "backend", ["Java", "Spring", "Hibernate", "Oracle", "Banking"], 12,
     "Kiến trúc sư phần mềm ngân hàng 12 năm với Java, Spring, Hibernate và Oracle. Chia sẻ kinh nghiệm hệ thống "
     "giao dịch, bảo mật và phỏng vấn Java.", 400000, 3.9, 15, [(1, "20:00", "22:00")]),
    ("b7", "Vũ Minh Quân", "backend", ["PHP", "Laravel", "MySQL", "Clean Code"], 4,
     "Lập trình viên PHP Laravel 4 năm, làm nhiều dự án web với MySQL. Hỗ trợ thiết kế cơ sở dữ liệu và viết code sạch.",
     100000, 0.0, 0, [(3, "18:00", "21:00"), (5, "18:00", "21:00")]),
    ("b8", "Ngô Thanh Sơn", "backend", ["System Design", "Java", "Scalability", "Interview Preparation", "Caching"], 11,
     "Staff engineer at a large tech company. I run system design interview practice: scalability, caching, sharding, "
     "message queues and distributed systems trade-offs.", 450000, 4.7, 40, [(6, "09:00", "12:00"), (7, "14:00", "17:00")]),
    ("b9", "Trịnh Bảo Ngọc", "backend", ["Node.js", "GraphQL", "AWS Lambda", "Serverless", "DynamoDB"], 3,
     "Backend developer focused on serverless: AWS Lambda, API Gateway, DynamoDB and GraphQL APIs with Node.js.",
     120000, 0.0, 0, [(2, "12:00", "13:30"), (4, "12:00", "13:30")]),
    ("b10", "Lý Hải Đăng", "backend", ["Rust", "C++", "Performance", "Systems Programming", "Concurrency"], 6,
     "Systems programmer writing Rust and C++: performance profiling, concurrency, memory safety. I mentor people "
     "moving into low-level and high-performance backend work.", 300000, 4.6, 6, [(3, "20:00", "22:30")]),
    # ---------------- frontend (7)
    ("f1", "Phạm Minh Anh", "frontend", ["React", "Next.js", "TypeScript", "Redux"], 7,
     "Frontend lead with 7 years of React and Next.js. I help with component architecture, state management and "
     "frontend interviews.", 250000, 4.7, 18, [(2, "19:00", "21:30"), (6, "09:00", "12:00")]),
    ("f2", "Đỗ Khánh Vy", "frontend", ["Vue.js", "Nuxt", "JavaScript", "Pinia"], 5,
     "Frontend developer chuyên Vue.js và Nuxt, nhận nhiều dự án freelance. Hướng dẫn xây dựng SPA và làm việc với khách hàng.",
     150000, 4.3, 9, [(1, "19:00", "21:00"), (4, "19:00", "21:00")]),
    ("f3", "Trương Quang Vinh", "frontend", ["Angular", "RxJS", "TypeScript", "Enterprise UI"], 8,
     "Angular developer building enterprise dashboards with RxJS and TypeScript; large codebase architecture and testing.",
     220000, 4.1, 7, [(3, "19:00", "21:00")]),
    ("f4", "Lâm Ngọc Hân", "frontend", ["CSS", "Design Systems", "Accessibility", "Figma", "HTML"], 6,
     "UI engineer 6 năm: CSS, HTML, design system, accessibility và làm việc với Figma. Giúp người mới nắm vững nền "
     "tảng giao diện web.", 180000, 4.8, 22, [(6, "14:00", "17:00"), (7, "14:00", "17:00")]),
    ("f5", "Huỳnh Tấn Phát", "frontend", ["React", "Jest", "Cypress", "Testing Library", "Performance"], 4,
     "React developer obsessed with testing: unit tests with Jest and Testing Library, end-to-end tests with Cypress.",
     160000, 0.0, 0, [(2, "20:00", "22:00"), (5, "20:00", "22:00")]),
    ("f6", "Cao Thị Lan", "frontend", ["Web Performance", "Webpack", "Vite", "JavaScript", "Core Web Vitals"], 9,
     "Front-end performance specialist: Core Web Vitals, bundling with Webpack and Vite, lazy loading and caching.",
     300000, 4.5, 11, [(1, "12:00", "13:00"), (3, "12:00", "13:00")]),
    ("f7", "Mai Anh Tuấn", "frontend", ["HTML", "CSS", "JavaScript", "Svelte"], 2,
     "Mentor cho người mới bắt đầu: HTML, CSS, JavaScript cơ bản và làm website đầu tiên với Svelte.", 0, 4.0, 3,
     [(6, "19:00", "21:00"), (7, "19:00", "21:00")]),
    # ---------------- data (8)
    ("d1", "Vũ Khánh Linh", "data", ["Python", "Machine Learning", "scikit-learn", "Pandas"], 5,
     "Data scientist 5 năm, hướng dẫn machine learning cơ bản với Python, scikit-learn và Pandas: từ dữ liệu tới mô hình.",
     200000, 4.6, 14, [(4, "19:00", "21:00"), (6, "13:00", "16:00")]),
    ("d2", "Nguyễn Đức Minh", "data", ["Deep Learning", "PyTorch", "Computer Vision", "CNN"], 6,
     "Research engineer in deep learning and computer vision with PyTorch: CNNs, detection and segmentation models.",
     280000, 4.8, 10, [(2, "20:00", "22:00")]),
    ("d3", "Trần Thảo Nguyên", "data", ["NLP", "Transformers", "LLM", "Python"], 4,
     "Kỹ sư NLP xử lý tiếng Việt, mô hình Transformers và ứng dụng mô hình ngôn ngữ lớn (LLM).", 250000, 4.7, 9,
     [(3, "19:00", "21:00"), (7, "09:00", "11:00")]),
    ("d4", "Bùi Thanh Hải", "data", ["Data Engineering", "Spark", "Airflow", "Kafka", "Python"], 8,
     "Data engineer building batch and streaming pipelines with Spark, Airflow and Kafka on cloud data platforms.",
     300000, 4.4, 13, [(1, "19:00", "21:00"), (5, "19:00", "21:00")]),
    ("d5", "Lê Thị Hồng", "data", ["SQL", "Power BI", "Data Analysis", "Excel", "Visualization"], 6,
     "Chuyên viên phân tích dữ liệu: SQL, Power BI, Excel và trực quan hoá dữ liệu cho báo cáo kinh doanh.", 150000,
     4.5, 16, [(6, "08:00", "11:00")]),
    ("d6", "Phạm Quốc Khánh", "data", ["Statistics", "A/B Testing", "R", "Experiment Design"], 10,
     "Statistician with 10 years in experimentation: A/B testing, hypothesis testing and R for analysis.", 220000, 4.0, 4,
     [(2, "12:00", "13:00")]),
    ("d7", "Đinh Hoài Nam", "data", ["MLOps", "MLflow", "Kubernetes", "Model Deployment", "Docker"], 5,
     "MLOps engineer: deploying ML models to production, MLflow tracking, monitoring and serving on Kubernetes.",
     260000, 0.0, 0, [(4, "20:00", "22:00")]),
    ("d8", "Hồ Ngọc Diệp", "data", ["Data Warehouse", "dbt", "BigQuery", "Snowflake", "SQL"], 7,
     "Kỹ sư dữ liệu xây dựng kho dữ liệu với dbt, BigQuery và Snowflake; mô hình hoá dữ liệu cho phân tích.", 240000,
     4.2, 6, [(3, "19:00", "21:00")]),
    # ---------------- devops (6)
    ("o1", "Đỗ Thành Nam", "devops", ["Kubernetes", "Docker", "Helm", "Microservices"], 8,
     "DevOps engineer vận hành Kubernetes cho hệ thống hàng triệu người dùng. Hướng dẫn Docker, Helm và triển khai "
     "microservices.", 350000, 4.7, 19, [(3, "20:00", "22:00"), (7, "14:00", "17:00")]),
    ("o2", "Kiều Minh Trí", "devops", ["AWS", "Terraform", "Cloud Architecture", "Infrastructure as Code"], 9,
     "Cloud architect: AWS, Terraform and infrastructure as code. I help people prepare for AWS certifications.",
     380000, 4.6, 12, [(6, "09:00", "12:00")]),
    ("o3", "Phùng Thị Thu", "devops", ["CI/CD", "GitHub Actions", "Jenkins", "GitLab CI"], 5,
     "Xây dựng pipeline CI/CD với GitHub Actions, Jenkins và GitLab CI cho nhiều team phát triển.", 180000, 4.3, 8,
     [(2, "19:00", "21:00"), (4, "19:00", "21:00")]),
    ("o4", "Tạ Quang Dũng", "devops", ["Linux", "Networking", "Bash", "SRE", "Incident Response"], 12,
     "Site reliability engineer: Linux internals, networking, Bash automation and incident response on-call.", 300000,
     4.1, 5, [(1, "20:00", "22:00")]),
    ("o5", "Lương Bích Ngọc", "devops", ["Azure", "DevSecOps", "Security", "Kubernetes"], 6,
     "DevSecOps on Azure: security scanning in pipelines, policy as code and secure Kubernetes clusters.", 260000, 0.0, 0,
     [(5, "19:00", "21:00")]),
    ("o6", "Nghiêm Văn Lực", "devops", ["Prometheus", "Grafana", "Observability", "ELK"], 7,
     "Chuyên gia giám sát hệ thống: Prometheus, Grafana, ELK, thiết lập cảnh báo và observability cho production.",
     240000, 4.5, 10, [(6, "14:00", "17:00")]),
    # ---------------- mobile (6)
    ("m1", "Hà Văn Thịnh", "mobile", ["Android", "Kotlin", "Jetpack Compose", "MVVM"], 6,
     "Lập trình viên Android 6 năm với Kotlin và Jetpack Compose, kiến trúc MVVM. Hướng dẫn làm app Android từ đầu.",
     220000, 4.6, 12, [(2, "19:00", "21:00"), (6, "09:00", "11:00")]),
    ("m2", "Doãn Thu Trang", "mobile", ["iOS", "Swift", "SwiftUI", "App Store"], 7,
     "iOS engineer with Swift and SwiftUI; I guide people through their first App Store release.", 260000, 4.7, 15,
     [(3, "19:00", "21:00")]),
    ("m3", "Châu Gia Bảo", "mobile", ["Flutter", "Dart", "Firebase", "Cross-platform"], 4,
     "Phát triển ứng dụng đa nền tảng bằng Flutter và Dart, tích hợp Firebase cho cả Android và iOS.", 170000, 4.4, 9,
     [(5, "19:00", "21:00"), (7, "09:00", "11:00")]),
    ("m4", "Viên Minh Khôi", "mobile", ["React Native", "TypeScript", "Expo", "Cross-platform"], 5,
     "React Native developer using TypeScript and Expo to ship cross-platform apps.", 200000, 4.2, 7,
     [(1, "20:00", "22:00")]),
    ("m5", "Tôn Nữ Quỳnh", "mobile", ["Mobile UI", "UX", "Figma", "App Store", "Google Play"], 3,
     "Thiết kế giao diện ứng dụng di động, trải nghiệm người dùng và phát hành lên App Store, Google Play.", 0, 0.0, 0,
     [(6, "14:00", "16:00")]),
    ("m6", "Quách Đình Phong", "mobile", ["Kotlin Multiplatform", "Android", "Clean Architecture", "Kotlin"], 9,
     "Android architect: Kotlin, Kotlin Multiplatform and clean architecture for large mobile codebases.", 300000, 4.0, 4,
     [(4, "20:00", "22:00")]),

    # ================ Mở rộng (bộ khó): mỗi lĩnh vực thêm mentor GÂY NHIỄU để re-rank thật sự phải chọn lọc ================
    # Năm kiểu, ghi ở cuối mỗi dòng chú thích: [bản sao kém] đúng chuyên môn nhưng rating thấp / lịch lệch / phản hồi
    # chậm; [mới] đúng chuyên môn, chưa có đánh giá (cold-start); [mồi từ khoá] trùng chữ nhưng khác chuyên môn;
    # [mồi chung chung] nổi tiếng, rating cao nhưng chỉ dạy kỹ năng mềm; [đúng chuyên môn] thêm một lựa chọn tốt.
    # ---------------- backend (+7 → 17)
    ("b11", "Mạc Văn Toàn", "backend", ["Java", "Spring Boot", "Microservices", "REST API", "Docker"], 6,  # bản sao kém
     "Backend developer Java Spring Boot 6 năm, xây dựng microservices và REST API, đóng gói bằng Docker.", 200000, 3.6,
     10, [(6, "08:00", "10:00")]),
    ("b12", "Khúc Thị Phượng", "backend", ["Career Coaching", "Soft Skills", "Agile", "Teamwork"], 15,  # mồi chung chung
     "Engineering manager 15 năm, giúp lập trình viên backend phát triển sự nghiệp, kỹ năng mềm, chuẩn bị phỏng vấn và "
     "làm việc nhóm Agile.", 500000, 4.9, 50, [(1, "19:00", "22:00"), (3, "19:00", "22:00"), (6, "09:00", "12:00")]),
    ("b13", "Andrew Ly", "backend", ["Python", "FastAPI", "PostgreSQL", "SQLAlchemy", "Query Optimization"], 3,  # mới
     "Python developer building FastAPI services on PostgreSQL with SQLAlchemy; I enjoy query optimization and indexing.",
     100000, 0.0, 0, [(6, "13:00", "17:00")]),
    ("b14", "Ông Thế Vinh", "backend", ["Node.js", "npm", "CLI Tools", "Open Source"], 5,  # mồi từ khoá
     "Maintainer of open-source Node.js command-line tools and npm packages. I mentor people who want to contribute to "
     "open source.", 150000, 4.6, 12, [(2, "20:00", "22:00"), (4, "20:00", "22:00")]),
    ("b15", "Âu Dương Khải", "backend", ["Go", "Microservices", "gRPC", "PostgreSQL"], 4,  # bản sao kém
     "Go developer viết microservices giao tiếp qua gRPC, lưu trữ PostgreSQL.", 200000, 3.5, 6, [(1, "07:00", "09:00")]),
    ("b16", "Giang Thị Thảo", "backend", ["Java", "Selenium", "Test Automation", "TestNG"], 7,  # mồi từ khoá
     "QA automation engineer 7 năm viết test tự động bằng Java, Selenium và TestNG cho các dự án web.", 180000, 4.4, 9,
     [(1, "19:00", "21:00"), (3, "19:00", "21:00")]),
    ("b17", "Ninh Đức Thắng", "backend", ["System Design", "Distributed Systems", "Scalability", "Microservices", "Kafka"],
     8, "Principal engineer: luyện phỏng vấn system design, thiết kế hệ thống phân tán, mở rộng quy mô, Kafka và "  # đúng
     "microservices.", 350000, 4.6, 14, [(6, "09:00", "12:00"), (7, "09:00", "12:00")]),
    # ---------------- frontend (+9 → 16)
    ("f8", "Bạch Minh Châu", "frontend", ["React", "Next.js", "TypeScript", "Tailwind CSS"], 3,  # mới
     "Frontend developer làm sản phẩm bằng React, Next.js, TypeScript và Tailwind CSS.", 100000, 0.0, 0,
     [(2, "19:00", "21:00"), (6, "09:00", "11:00")]),
    ("f9", "Steven Kha", "frontend", ["Leadership", "Code Review", "Career Growth", "Hiring"], 14,  # mồi chung chung
     "Engineering director who has hired 100+ frontend developers. I coach on leadership, code review culture and career "
     "growth.", 500000, 4.9, 35, [(2, "19:00", "22:00"), (6, "09:00", "12:00"), (7, "14:00", "17:00")]),
    ("f10", "Diệp Gia Hân", "frontend", ["Vue.js", "Nuxt", "Vuetify", "JavaScript"], 4,  # bản sao kém
     "Lập trình viên Vue.js và Nuxt, dùng Vuetify làm giao diện cho các dự án nhỏ.", 120000, 3.7, 8,
     [(6, "08:00", "10:00")]),
    ("f11", "Rachel Nguyen", "frontend", ["Playwright", "Cypress", "E2E Testing", "TypeScript"], 5,  # đúng chuyên môn
     "Test engineer for web apps: end-to-end testing with Playwright and Cypress in TypeScript, flaky test hunting.",
     170000, 4.4, 9, [(5, "19:00", "21:00")]),
    ("f12", "Thân Bảo Trâm", "frontend", ["Design Systems", "Storybook", "Accessibility", "React", "CSS"], 7,  # đúng
     "Xây dựng design system và thư viện component với React, Storybook; chú trọng accessibility và CSS.", 230000, 4.6, 12,
     [(6, "14:00", "17:00")]),
    ("f13", "Kim Ngọc Mai", "frontend", ["HTML", "CSS", "JavaScript", "Responsive Design"], 4,  # đúng chuyên môn
     "Dạy người mới HTML, CSS, JavaScript và responsive design, làm website hoàn chỉnh đầu tiên.", 90000, 4.5, 20,
     [(6, "19:00", "21:00"), (7, "19:00", "21:00")]),
    ("f14", "Lộc Văn Hiếu", "frontend", ["Performance Marketing", "SEO", "Google Analytics", "Landing Pages"], 8,  # mồi
     "Chuyên gia SEO và performance marketing: tối ưu landing page, đo lường bằng Google Analytics, tăng tốc chuyển đổi.",
     200000, 4.7, 18, [(1, "12:00", "13:00"), (3, "12:00", "13:00")]),
    ("f15", "Ivan Trinh", "frontend", ["Vite", "Rollup", "Webpack", "Bundle Optimization", "JavaScript"], 4,  # mới
     "Build tooling engineer: Vite, Rollup and Webpack configuration, code splitting and bundle optimization.", 150000, 0.0,
     0, [(1, "13:00", "15:00"), (3, "13:00", "15:00")]),
    ("f16", "Tiêu Hoàng Nam", "frontend", ["Angular", "NgRx", "RxJS", "TypeScript"], 6,  # mồi từ khoá (khác framework)
     "Angular developer: state management with NgRx and RxJS in large TypeScript applications.", 200000, 4.3, 10,
     [(2, "19:00", "21:00")]),
    # ---------------- data (+8 → 16)
    ("d9", "Chung Thế Anh", "data", ["Python", "Machine Learning", "scikit-learn", "XGBoost"], 4,  # bản sao kém
     "Hướng dẫn machine learning với Python, scikit-learn và XGBoost cho người mới.", 150000, 3.6, 7,
     [(1, "07:00", "08:30")]),
    ("d10", "Tạ Minh Nhật", "data", ["LLM", "LangChain", "RAG", "Prompt Engineering", "Python"], 3,  # mới
     "Xây dựng ứng dụng mô hình ngôn ngữ lớn (LLM) với LangChain, RAG và prompt engineering, có dự án tiếng Việt.",
     200000, 0.0, 0, [(3, "19:00", "21:00"), (7, "09:00", "11:00")]),
    ("d11", "Hứa Thanh Tú", "data", ["Research", "Paper Writing", "Academic Career", "Mathematics"], 12,  # mồi chung chung
     "Tiến sĩ AI hướng dẫn nghiên cứu khoa học, viết bài báo và nền tảng toán cho trí tuệ nhân tạo.", 450000, 4.9, 25,
     [(2, "19:00", "21:00"), (4, "19:00", "21:00"), (6, "08:00", "16:00")]),
    ("d12", "Olivia Dang", "data", ["Kafka", "Flink", "Spark Streaming", "Python"], 6,  # đúng chuyên môn
     "Streaming data engineer: real-time pipelines with Kafka, Flink and Spark Streaming.", 280000, 4.5, 11,
     [(1, "19:00", "21:00"), (5, "19:00", "21:00")]),
    ("d13", "Lục Thu Hằng", "data", ["SQL", "Tableau", "Power BI", "Data Visualization"], 2,  # mới
     "Data analyst trẻ: SQL, Tableau, Power BI và trực quan hoá dữ liệu cho dashboard kinh doanh.", 80000, 0.0, 0,
     [(6, "08:00", "11:00")]),
    ("d14", "Mẫn Văn Quý", "data", ["Excel", "Accounting", "Financial Modeling", "VBA"], 15,  # mồi từ khoá
     "Kế toán trưởng 15 năm, hướng dẫn Excel nâng cao, VBA và mô hình tài chính doanh nghiệp.", 300000, 4.8, 30,
     [(6, "08:00", "11:00")]),
    ("d15", "Peter Ha", "data", ["Computer Vision", "OpenCV", "PyTorch", "Object Detection"], 5,  # đúng chuyên môn
     "Computer vision engineer: OpenCV, PyTorch and object detection models for production cameras.", 250000, 4.0, 4,
     [(2, "20:00", "22:00")]),
    ("d16", "Văn Thị Ánh", "data", ["MLOps", "Kubeflow", "Docker", "CI/CD", "Monitoring"], 7,  # đúng chuyên môn
     "Kỹ sư MLOps: đưa mô hình lên production với Kubeflow, Docker, CI/CD cho ML và giám sát mô hình.", 280000, 4.6, 9,
     [(4, "19:00", "21:00")]),
    # ---------------- devops (+9 → 15)
    ("o7", "Trần Đại Nghĩa", "devops", ["Kubernetes", "Docker", "Helm", "ArgoCD"], 4,  # bản sao kém
     "Vận hành Kubernetes với Docker, Helm và ArgoCD.", 200000, 3.5, 6, [(2, "07:00", "08:30")]),
    ("o8", "Jenny Vo", "devops", ["AWS", "Terraform", "CloudFormation", "AWS Certification"], 3,  # mới
     "AWS engineer helping people pass AWS certifications; infrastructure as code with Terraform and CloudFormation.",
     150000, 0.0, 0, [(6, "08:00", "11:00")]),
    ("o9", "Dương Quốc Hưng", "devops", ["Scrum", "Agile", "Team Leadership", "DevOps Culture"], 13,  # mồi chung chung
     "Agile coach giúp các team áp dụng văn hoá DevOps, Scrum và cải tiến quy trình làm việc.", 450000, 4.9, 30,
     [(2, "19:00", "21:00"), (4, "19:00", "21:00"), (6, "09:00", "12:00")]),
    ("o10", "Phó Minh Đức", "devops", ["GitHub Actions", "CI/CD", "Docker", "Automation"], 4,  # đúng chuyên môn
     "Thiết lập CI/CD với GitHub Actions, build Docker image và tự động hoá quy trình release.", 160000, 4.6, 10,
     [(2, "19:00", "21:00"), (4, "19:00", "21:00")]),
    ("o11", "Sam Truong", "devops", ["Grafana", "Prometheus", "Loki", "Alerting"], 3,  # mới
     "Observability engineer: Grafana dashboards, Prometheus metrics, Loki logs and alerting rules.", 140000, 0.0, 0,
     [(6, "13:00", "16:00")]),
    ("o12", "Bế Văn Cường", "devops", ["Cisco", "CCNA", "Network Engineering", "Routing"], 10,  # mồi từ khoá
     "Kỹ sư mạng Cisco 10 năm, hướng dẫn ôn thi CCNA, cấu hình routing và switching.", 250000, 4.7, 20,
     [(1, "19:00", "21:00")]),
    ("o13", "Chu Thanh Bình", "devops", ["SRE", "Linux", "On-call", "Incident Management", "Postmortems"], 9,  # đúng
     "SRE 9 năm: vận hành Linux, trực on-call, quản lý sự cố và viết postmortem.", 280000, 4.7, 12,
     [(1, "19:00", "22:00")]),
    ("o14", "Lina Ho", "devops", ["GCP", "Cloud Run", "Terraform", "BigQuery"], 5,  # đúng một phần
     "Google Cloud engineer: Cloud Run services, Terraform modules and BigQuery data platform.", 220000, 4.3, 7,
     [(3, "19:00", "21:00")]),
    ("o15", "Trương Thị Hạnh", "devops", ["Docker", "Docker Compose", "Linux Basics", "Containers"], 3,  # đúng chuyên môn
     "Hướng dẫn người mới Docker, Docker Compose và container từ con số 0.", 100000, 4.4, 15,
     [(3, "19:00", "21:00"), (7, "14:00", "17:00")]),
    # ---------------- mobile (+9 → 15)
    ("m7", "Hồ Sỹ Đạt", "mobile", ["Android", "Kotlin", "Jetpack Compose", "Room"], 5,  # bản sao kém
     "Android developer: Kotlin, Jetpack Compose và Room database.", 180000, 3.4, 8, [(1, "07:00", "08:30")]),
    ("m8", "Lucy Mai", "mobile", ["Swift", "SwiftUI", "Combine", "iOS"], 2,  # mới
     "Junior iOS developer sharing what I learned building SwiftUI apps with Combine.", 80000, 0.0, 0,
     [(3, "19:00", "21:00")]),
    ("m9", "Đào Trọng Nghĩa", "mobile", ["Flutter", "Dart", "Riverpod", "Bloc"], 5,  # đúng chuyên môn
     "Flutter developer 5 năm, quản lý state với Riverpod và Bloc, phát hành app cho Android và iOS.", 200000, 4.7, 14,
     [(5, "19:00", "21:00"), (7, "09:00", "11:00")]),
    ("m10", "Natalie Phung", "mobile", ["Product Management", "App Growth", "Monetization", "Analytics"], 11,  # chung chung
     "Mobile product manager: app growth, monetization strategy and product analytics for consumer apps.", 450000, 4.9,
     28, [(1, "19:00", "21:00"), (3, "19:00", "21:00"), (5, "19:00", "21:00")]),
    ("m11", "Kha Văn Lâm", "mobile", ["Swift Payments", "Banking", "ISO 20022", "Payment Systems"], 12,  # mồi từ khoá
     "Chuyên gia mobile banking: tích hợp thanh toán quốc tế SWIFT, chuẩn ISO 20022 và hệ thống thanh toán ngân hàng.",
     350000, 4.6, 15, [(3, "19:00", "21:00")]),
    ("m12", "Daniel Tieu", "mobile", ["React Native", "TypeScript", "Redux", "Mobile Testing"], 4,  # đúng chuyên môn
     "React Native developer: TypeScript, Redux and testing cross-platform mobile apps.", 190000, 4.5, 10,
     [(1, "19:00", "21:00")]),
    ("m13", "Phí Quang Huy", "mobile", ["Unity", "C#", "Game Development", "Mobile Games"], 6,  # khác chuyên môn
     "Lập trình game di động bằng Unity và C#, phát hành game lên store.", 220000, 4.5, 12, [(5, "19:00", "21:00")]),
    ("m14", "Yên Thị Thu", "mobile", ["Ionic", "Capacitor", "Angular", "Hybrid Apps"], 5,  # đúng một phần
     "Hybrid app developer: Ionic, Capacitor và Angular để làm app đa nền tảng từ một codebase web.", 170000, 4.2, 7,
     [(1, "19:00", "21:00"), (5, "19:00", "21:00")]),
    ("m15", "Alex Quan", "mobile", ["Jetpack Compose", "Kotlin", "Material Design", "Android"], 3,  # mới
     "Android developer focused on Jetpack Compose, Kotlin and Material Design.", 120000, 0.0, 0,
     [(2, "19:00", "21:00"), (6, "09:00", "11:00")]),
]

# key, tên, lĩnh vực, trình độ, kỹ năng, mục tiêu, ngôn ngữ mục tiêu (vi/en), ngày ưa thích, buổi, strong, partial
MENTEES = [
    # ---------------- backend (9)
    ("e01", "Trần Minh Khoa", "backend", "BEGINNER", ["Java", "SQL", "Git"],
     "Muốn trở thành backend developer Java, học Spring Boot và microservices, chuẩn bị phỏng vấn trong 6 tháng tới.",
     "vi", [1, 3], "EVENING", ["b1", "b6", "b8"], ["b4", "b5"]),
    ("e02", "Lê Thị Hoa", "backend", "BEGINNER", ["JavaScript", "HTML"],
     "Mình đang học Node.js, muốn xây dựng REST API với TypeScript và triển khai ứng dụng lên cloud.",
     "vi", [2, 4], "EVENING", ["b2", "b9"], ["b3", "b1"]),
    ("e03", "Kevin Nguyen", "backend", "INTERMEDIATE", ["Python", "SQL"],
     "I want to build high-performance APIs in Python with FastAPI and learn PostgreSQL query tuning.",
     "en", [6], "AFTERNOON", ["b3"], ["b4", "b2", "b10"]),
    ("e04", "Phạm Đức Anh", "backend", "ADVANCED", ["Java", "Kafka", "Docker"],
     "Chuẩn bị phỏng vấn system design cho các công ty lớn, cần luyện thiết kế hệ thống phân tán và khả năng mở rộng.",
     "vi", [6, 7], None, ["b8", "b4", "b1"], ["b10", "b6"]),
    ("e05", "Anna Tran", "backend", "INTERMEDIATE", ["Go", "Docker"],
     "Looking for guidance on Go microservices, gRPC communication and distributed caching with Redis.",
     "en", [2, 5], "EVENING", ["b4"], ["b1", "b8", "b10"]),
    ("e06", "Nguyễn Văn Hùng", "backend", "INTERMEDIATE", ["PHP", "Laravel", "MySQL"],
     "Em là lập trình viên PHP Laravel, muốn cải thiện thiết kế cơ sở dữ liệu MySQL và viết code sạch hơn.",
     "vi", [3, 5], "EVENING", ["b7"], ["b3", "b5"]),
    ("e07", "David Le", "backend", "BEGINNER", ["C#"],
     "Career switch into .NET backend development for enterprise applications with ASP.NET Core and SQL Server.",
     "en", [], None, ["b5"], ["b6", "b1"]),
    ("e08", "Đoàn Quang Minh", "backend", "ADVANCED", ["C++", "Linux"],
     "Muốn tìm hiểu lập trình hệ thống, tối ưu hiệu năng và học ngôn ngữ Rust.",
     "vi", [3], "EVENING", ["b10"], ["b4"]),
    ("e09", "Sophie Pham", "backend", "BEGINNER", ["JavaScript", "Node.js"],
     "I want to learn serverless backends with AWS Lambda and build GraphQL APIs.",
     "en", [2, 4], "AFTERNOON", ["b9"], ["b2"]),
    # ---------------- frontend (6)
    ("e10", "Ngô Bảo Châu", "frontend", "INTERMEDIATE", ["HTML", "CSS", "JavaScript"],
     "Muốn nâng cao kỹ năng React và Next.js để ứng tuyển vị trí frontend developer.",
     "vi", [2, 6], None, ["f1"], ["f5", "f6"]),
    ("e11", "Mark Vu", "frontend", "INTERMEDIATE", ["React", "JavaScript"],
     "I need help writing reliable tests for my React app with Jest and Cypress.",
     "en", [5], "EVENING", ["f5"], ["f1"]),
    ("e12", "Hoàng Thị Yến", "frontend", "BEGINNER", ["HTML", "CSS"],
     "Mình muốn học Vue.js và Nuxt để nhận dự án freelance.",
     "vi", [1, 4], "EVENING", ["f2"], ["f7"]),
    ("e13", "Linda Do", "frontend", "INTERMEDIATE", ["CSS", "Figma"],
     "Improve my UI skills and build an accessible design system and component library.",
     "en", [6, 7], "AFTERNOON", ["f4"], ["f1", "f3"]),
    ("e14", "Phan Văn Tài", "frontend", "BEGINNER", [],
     "Người mới hoàn toàn, muốn học HTML, CSS và JavaScript cơ bản để tự làm website.",
     "vi", [6, 7], "EVENING", ["f7", "f4"], ["f2"]),
    ("e15", "Chris Hoang", "frontend", "ADVANCED", ["React", "Webpack"],
     "Our web app loads slowly; I want to master web performance and bundling with Vite and Webpack.",
     "en", [1, 3], "AFTERNOON", ["f6"], ["f5", "f1"]),
    # ---------------- data (6)
    ("e16", "Trịnh Thu Trang", "data", "BEGINNER", ["Python", "Excel"],
     "Muốn bắt đầu với machine learning bằng Python, học scikit-learn và các thuật toán cơ bản.",
     "vi", [4, 6], None, ["d1"], ["d6", "d2"]),
    ("e17", "Jason Bui", "data", "INTERMEDIATE", ["Python", "NumPy"],
     "I want to work on computer vision projects using deep learning and PyTorch.",
     "en", [2], "EVENING", ["d2"], ["d3", "d1"]),
    ("e18", "Lê Hoàng Phúc", "data", "INTERMEDIATE", ["Python", "Machine Learning"],
     "Quan tâm xử lý ngôn ngữ tự nhiên tiếng Việt và ứng dụng mô hình ngôn ngữ lớn.",
     "vi", [3, 7], None, ["d3"], ["d2", "d1"]),
    ("e19", "Emily Ngo", "data", "INTERMEDIATE", ["SQL", "Python"],
     "Become a data engineer: build data pipelines with Spark and Airflow, including streaming data.",
     "en", [1, 5], "EVENING", ["d4", "d8"], ["d7"]),
    ("e20", "Đặng Minh Thư", "data", "BEGINNER", ["Excel"],
     "Muốn làm data analyst, thành thạo SQL, Power BI và trực quan hoá dữ liệu.",
     "vi", [6], "MORNING", ["d5"], ["d8", "d6"]),
    ("e21", "Võ Thành Đạt", "data", "ADVANCED", ["Python", "Machine Learning", "Docker"],
     "Học cách triển khai mô hình machine learning lên production, theo dõi và vận hành mô hình.",
     "vi", [4], "EVENING", ["d7"], ["d1", "d4"]),
    # ---------------- devops (5)
    ("e22", "Nguyễn Thanh Tâm", "devops", "BEGINNER", ["Linux"],
     "Muốn học Docker và Kubernetes để triển khai ứng dụng microservices.",
     "vi", [3, 7], None, ["o1"], ["o3", "o2"]),
    ("e23", "Ryan Tran", "devops", "INTERMEDIATE", ["AWS", "Linux"],
     "Preparing for the AWS certification and learning infrastructure as code with Terraform.",
     "en", [6], "MORNING", ["o2"], ["o5"]),
    ("e24", "Bùi Thị Ngân", "devops", "INTERMEDIATE", ["Git", "Docker"],
     "Xây dựng pipeline CI/CD tự động cho team bằng GitHub Actions.",
     "vi", [2, 4], "EVENING", ["o3"], ["o1"]),
    ("e25", "Tom Dinh", "devops", "INTERMEDIATE", ["Docker", "Linux"],
     "Set up monitoring and alerting for production systems with Prometheus and Grafana.",
     "en", [6], "AFTERNOON", ["o6"], ["o4"]),
    ("e26", "Lý Văn Khang", "devops", "INTERMEDIATE", ["Linux"],
     "Muốn trở thành SRE, củng cố kiến thức Linux, mạng máy tính và xử lý sự cố.",
     "vi", [1], "EVENING", ["o4"], ["o6", "o1"]),
    # ---------------- mobile (4)
    ("e27", "Hồ Minh Nhật", "mobile", "BEGINNER", ["Java"],
     "Muốn phát triển ứng dụng Android bằng Kotlin và Jetpack Compose.",
     "vi", [2, 6], None, ["m1", "m6"], ["m3"]),
    ("e28", "Grace Lam", "mobile", "BEGINNER", ["Swift"],
     "Learn iOS development with Swift and SwiftUI to publish my first app.",
     "en", [3], "EVENING", ["m2"], ["m5"]),
    ("e29", "Trần Quốc Việt", "mobile", "INTERMEDIATE", ["Dart"],
     "Muốn làm app đa nền tảng bằng Flutter cho cả Android và iOS.",
     "vi", [5, 7], None, ["m3"], ["m4"]),
    ("e30", "Henry Phan", "mobile", "INTERMEDIATE", ["TypeScript", "React"],
     "Build cross-platform mobile apps with React Native using my TypeScript experience.",
     "en", [1], "EVENING", ["m4"], ["m3"]),
]

# Tập KHÓ (26 mentee) — bổ sung sau khi thấy tập gốc quá dễ: mục tiêu của 30 mentee đầu ghi NGUYÊN VĂN tên kỹ năng
# của mentor ("học Spring Boot") nên chỉ đếm từ khoá đã đạt NDCG@10 ngang pipeline. Ở đây mục tiêu KHÔNG chép tên kỹ
# năng của mentor mà dùng một trong ba cách viết thường gặp ở người dùng thật (cột cuối `kind`):
#   synonym    — viết tắt / biến thể / tên tiếng Việt của kỹ năng (k8s, ReactJS, golang, học máy)
#   paraphrase — mô tả nhu cầu, không nêu công nghệ ("trang web tải quá chậm trên điện thoại")
#   crosslang  — mục tiêu tiếng Việt diễn đạt khái niệm, hồ sơ mentor tiếng Anh
# Nhãn nháp chấm theo nội dung như tập gốc. Lưu ý trung thực: cùng một người viết tập khó và bảng đồng nghĩa
# skill_match.SKILL_ALIASES, nên với nhóm synonym/crosslang từ khoá có lợi thế; nhóm paraphrase không có cụm nào nằm
# trong bảng đồng nghĩa (kiểm tra ở check_dataset) — đó là phần chỉ embedding mới hiểu được.
HARD_MENTEES = [
    # ---------------- backend (7)
    ("h01", "Tạ Minh Phát", "backend", "INTERMEDIATE", ["Python"],
     "Muốn học golang để viết các service giao tiếp với nhau qua RPC và dùng bộ nhớ đệm cho nhanh.",
     "vi", [2, 5], "EVENING", ["b4"], ["b8", "b1"], "synonym"),
    ("h02", "Lâm Quốc Huy", "backend", "ADVANCED", ["Java"],
     "Sắp phỏng vấn vòng kiến trúc ở công ty công nghệ lớn, cần luyện cách làm cho sản phẩm chịu được hàng triệu người "
     "dùng cùng lúc.", "vi", [6, 7], None, ["b8"], ["b4", "b1"], "paraphrase"),
    ("h03", "Olivia Ho", "backend", "BEGINNER", ["HTML", "CSS"],
     "Moving from JS frontend work to the server side: I want to build APIs on Node with TS.",
     "en", [2, 4], "EVENING", ["b2"], ["b9"], "synonym"),
    ("h04", "Kim Ngọc Bích", "backend", "BEGINNER", ["JavaScript"],
     "Muốn viết phần xử lý phía máy chủ mà không phải tự quản lý máy chủ, chạy trên nền tảng đám mây của Amazon.",
     "vi", [2, 4], "AFTERNOON", ["b9"], ["b2"], "crosslang"),
    ("h05", "Đào Văn Lộc", "backend", "BEGINNER", ["SQL"],
     "Em muốn làm phần mềm quản lý nội bộ cho doanh nghiệp trên hệ sinh thái lập trình của Microsoft.",
     "vi", [6, 7], "MORNING", ["b5"], ["b6"], "paraphrase"),
    ("h06", "Nathan Trinh", "backend", "ADVANCED", ["C"],
     "I want to write fast, memory-safe low-level code and really understand multithreading.",
     "en", [3], "EVENING", ["b10"], ["b4"], "paraphrase"),
    ("h07", "Mạc Thị Thu", "backend", "INTERMEDIATE", ["Python"],
     "Học Postgres và tối ưu truy vấn cho API viết bằng py.",
     "vi", [6], "AFTERNOON", ["b3"], ["b1"], "synonym"),
    # ---------------- frontend (6)
    ("h08", "Tống Gia Hân", "frontend", "INTERMEDIATE", ["HTML", "CSS", "JavaScript"],
     "Muốn thành thạo ReactJS và NextJS để đi làm.",
     "vi", [2, 6], None, ["f1"], ["f5"], "synonym"),
    ("h09", "Lucas Pham", "frontend", "ADVANCED", ["React"],
     "Our pages take forever to load on phones; I want to make the site feel instant.",
     "en", [1, 3], "AFTERNOON", ["f6"], ["f5"], "paraphrase"),
    ("h10", "Văn Thị Mỹ", "frontend", "INTERMEDIATE", ["React"],
     "Muốn viết kiểm thử tự động cho giao diện React, kể cả kiểm thử đầu-cuối trên trình duyệt.",
     "vi", [2, 5], "EVENING", ["f5"], ["f1"], "crosslang"),
    ("h11", "Ninh Văn Bình", "frontend", "BEGINNER", [],
     "Người mới hoàn toàn, muốn tự làm trang web giới thiệu bản thân đầu tiên.",
     "vi", [6, 7], "EVENING", ["f7"], ["f4", "f2"], "paraphrase"),
    ("h12", "Zoe Dang", "frontend", "INTERMEDIATE", ["Figma"],
     "Make our product usable for people relying on screen readers and keep our components visually consistent.",
     "en", [6, 7], "AFTERNOON", ["f4"], ["f3", "f1"], "paraphrase"),
    ("h13", "Lại Thanh Tú", "frontend", "BEGINNER", ["HTML"],
     "Làm SPA bằng Vue để nhận job freelance.",
     "vi", [1, 4], "EVENING", ["f2"], ["f7"], "synonym"),
    # ---------------- data (6)
    ("h14", "Khúc Thị Hạnh", "data", "BEGINNER", ["Excel"],
     "Bắt đầu với học máy, muốn xây mô hình dự đoán từ dữ liệu dạng bảng.",
     "vi", [4, 6], None, ["d1"], ["d6"], "crosslang"),
    ("h15", "Ông Văn Tiến", "data", "INTERMEDIATE", ["Python"],
     "Muốn làm dự án thị giác máy tính: nhận diện vật thể trong ảnh bằng mạng nơ-ron.",
     "vi", [2], "EVENING", ["d2"], ["d1"], "crosslang"),
    ("h16", "Ethan Vo", "data", "INTERMEDIATE", ["Python"],
     "Build a chatbot that understands Vietnamese using large language models.",
     "en", [3, 7], None, ["d3"], ["d2"], "synonym"),
    ("h17", "Giáp Thị Loan", "data", "BEGINNER", ["Excel"],
     "Công ty cần người làm báo cáo doanh thu hằng tuần, mình muốn học cách lấy số liệu từ cơ sở dữ liệu và vẽ biểu đồ.",
     "vi", [6], "MORNING", ["d5"], ["d8"], "paraphrase"),
    ("h18", "Mia Nguyen", "data", "ADVANCED", ["Python", "scikit-learn"],
     "My model works in a notebook; I need to ship it to real users and keep it running reliably.",
     "en", [4], "EVENING", ["d7"], ["d4"], "paraphrase"),
    ("h19", "Hứa Minh Đức", "data", "INTERMEDIATE", ["SQL"],
     "Muốn biết cách chứng minh một tính năng mới có thật sự làm tăng tỉ lệ mua hàng hay chỉ do ngẫu nhiên.",
     "vi", [2], "AFTERNOON", ["d6"], ["d5"], "paraphrase"),
    # ---------------- devops (4)
    ("h20", "Âu Thị Kiều", "devops", "BEGINNER", ["Linux"],
     "Học k8s và đóng gói ứng dụng vào container.",
     "vi", [3, 7], None, ["o1"], ["o5", "o3"], "synonym"),
    ("h21", "Leo Truong", "devops", "INTERMEDIATE", ["Linux"],
     "I keep getting woken up at night; I want to know when production breaks before users notice.",
     "en", [6], "AFTERNOON", ["o6"], ["o4"], "paraphrase"),
    ("h22", "Phí Văn Hậu", "devops", "INTERMEDIATE", ["Git"],
     "Mỗi lần gộp code là phải đưa lên server bằng tay, muốn tự động hoá việc build và phát hành.",
     "vi", [2, 4], "EVENING", ["o3"], ["o1"], "paraphrase"),
    ("h23", "Diệp Thị Hoa", "devops", "INTERMEDIATE", ["Linux"],
     "Muốn thi chứng chỉ đám mây của Amazon và quản lý hạ tầng bằng các file cấu hình.",
     "vi", [6], "MORNING", ["o2"], ["o5"], "crosslang"),
    # ---------------- mobile (3)
    ("h24", "Ava Le", "mobile", "BEGINNER", [],
     "Build my first iPhone app with Swift UI and get it published.",
     "en", [3], "EVENING", ["m2"], ["m5"], "synonym"),
    ("h25", "Thân Văn Kiên", "mobile", "INTERMEDIATE", ["Java"],
     "Muốn viết một bộ mã chạy được trên cả điện thoại Android lẫn iPhone, ưu tiên bộ công cụ của Google.",
     "vi", [5, 7], None, ["m3"], ["m4", "m6"], "paraphrase"),
    ("h26", "Bạch Ngọc Ánh", "mobile", "INTERMEDIATE", ["JavaScript"],
     "Học RN để làm app di động, đã biết ReactJS.",
     "vi", [1], "EVENING", ["m4"], ["m3"], "synonym"),
]

TIME_WINDOWS = {"MORNING": ("06:00", "12:00"), "AFTERNOON": ("12:00", "18:00"), "EVENING": ("18:00", "23:00")}

# Trung vị giờ phản hồi giả lập cho bộ đánh giá, gồm cả trường hợp chưa có dữ liệu.
MEDIAN_RESPONSE_HOURS = {
    "b1": 8, "b2": 24, "b3": 36, "b4": None, "b5": 72, "b6": 96, "b7": 20, "b8": 48, "b9": 73, "b10": None,
    "f1": 12, "f2": 36, "f3": 80, "f4": 24, "f5": None, "f6": 72, "f7": 18,
    "d1": 9, "d2": 32, "d3": 96, "d4": 72, "d5": 24, "d6": None, "d7": 56, "d8": 16,
    "o1": 24, "o2": 50, "o3": None, "o4": 84, "o5": 18, "o6": 72,
    "m1": 16, "m2": 72, "m3": 76, "m4": 22, "m5": None, "m6": 40,
    # bộ mở rộng: bản sao kém phản hồi chậm, mồi chung chung phản hồi nhanh (khó phân biệt nếu chỉ nhìn tín hiệu phụ)
    "b11": 90, "b12": 6, "b13": None, "b14": 20, "b15": 100, "b16": 30, "b17": 12,
    "f8": None, "f9": 8, "f10": 90, "f11": 24, "f12": 16, "f13": 10, "f14": 12, "f15": None, "f16": 40,
    "d9": 96, "d10": None, "d11": 6, "d12": 20, "d13": None, "d14": 8, "d15": 30, "d16": 14,
    "o7": 100, "o8": None, "o9": 6, "o10": 12, "o11": None, "o12": 10, "o13": 8, "o14": 48, "o15": 18,
    "m7": 110, "m8": None, "m9": 12, "m10": 6, "m11": 20, "m12": 16, "m13": 24, "m14": 36, "m15": None,
}

# Nhãn nháp của mentee với mentor bộ mở rộng: (strong, partial). Cùng nguyên tắc chấm — CHỈ theo nội dung (mentor có
# dạy được đúng mục tiêu không), không xét rating, lịch, giá. Mentor không có tên ở đây = 0 (cùng lĩnh vực, khác
# chuyên môn), kể cả mồi từ khoá và mồi chung chung.
EXTRA_LABELS = {
    "e01": (["b11"], ["b12", "b17"]),
    "e02": ([], ["b14"]),
    "e03": (["b13"], []),
    "e04": (["b17"], ["b12"]),
    "e05": (["b15"], ["b17"]),
    "e10": (["f8"], ["f9"]),
    "e11": (["f11"], []),
    "e12": (["f10"], ["f13"]),
    "e13": (["f12"], []),
    "e14": (["f13"], []),
    "e15": (["f15"], []),
    "e16": (["d9"], []),
    "e17": (["d15"], []),
    "e18": (["d10"], []),
    "e19": (["d12"], []),
    "e20": (["d13"], []),
    "e21": (["d16"], ["d9"]),
    "e22": (["o7", "o15"], []),
    "e23": (["o8"], ["o14"]),
    "e24": (["o10"], []),
    "e25": (["o11"], ["o13"]),
    "e26": (["o13"], ["o12"]),
    "e27": (["m7", "m15"], []),
    "e28": (["m8"], []),
    "e29": (["m9"], ["m14"]),
    "e30": (["m12"], ["m14"]),
    # tập khó với mentor bộ mở rộng
    "h01": (["b15"], ["b17"]),
    "h02": (["b17"], ["b12"]),
    "h03": ([], ["b14"]),
    "h07": (["b13"], []),
    "h08": (["f8"], ["f9"]),
    "h09": ([], ["f15"]),
    "h10": (["f11"], []),
    "h11": (["f13"], []),
    "h12": (["f12"], []),
    "h13": (["f10"], []),
    "h14": (["d9"], []),
    "h15": (["d15"], []),
    "h16": (["d10"], []),
    "h17": (["d13"], []),
    "h18": (["d16"], []),
    "h20": (["o7", "o15"], []),
    "h21": (["o11"], ["o13"]),
    "h22": (["o10"], []),
    "h23": (["o8"], ["o14"]),
    "h24": (["m8"], []),
    "h25": (["m9"], ["m14"]),
    "h26": (["m12"], ["m14"]),
}


# Sở thích lịch học (preferred_days, preferred_time_of_day) viết tay ban đầu được chép từ lịch rảnh của mentor phù hợp
# nhất, nên "khớp lịch" tương quan mạnh với nhãn nội dung (trung bình 0.83 ở nhãn 2 so với 0.12 ở nhãn 0) — re-rank sẽ
# được "thưởng" độ liên quan nhờ rò rỉ dữ liệu chứ không nhờ thuật toán. Hoán vị sở thích giữa các mentee bằng seed
# cố định (không mentee nào giữ sở thích của mình) cắt mối liên hệ đó mà vẫn giữ phân phối lịch thực tế;
# check_dataset() chặn rò rỉ quay lại.
PREFERENCE_SEED = 2026
MAX_SCHEDULE_LEAK = 0.15


def _preference_permutation(n: int) -> list[int]:
    import random
    rng = random.Random(PREFERENCE_SEED)
    while True:
        order = list(range(n))
        rng.shuffle(order)
        if all(i != j for i, j in enumerate(order)):
            return order


def mentor_dicts() -> list[dict]:
    keys = ["key", "display_name", "domain", "skills", "years_experience", "bio", "hourly_rate", "rating",
            "rating_count", "slots"]
    return [dict(zip(keys, m), median_response_hours=MEDIAN_RESPONSE_HOURS[m[0]]) for m in MENTORS]


def mentee_dicts() -> list[dict]:
    keys = ["key", "display_name", "domain", "current_level", "skills", "goal", "goal_language", "preferred_days",
            "preferred_time_of_day", "strong", "partial", "kind"]
    out = []
    for m in [t + ("literal",) for t in MENTEES] + list(HARD_MENTEES):
        e = dict(zip(keys, m))
        strong, partial = EXTRA_LABELS.get(e["key"], ([], []))
        e["strong"], e["partial"] = list(e["strong"]) + strong, list(e["partial"]) + partial
        out.append(e)
    prefs = [(e["preferred_days"], e["preferred_time_of_day"]) for e in out]
    for e, j in zip(out, _preference_permutation(len(out))):
        e["preferred_days"], e["preferred_time_of_day"] = prefs[j]
    return out


def schedule_leak() -> float:
    """Chênh lệch trung bình "khớp lịch" giữa cặp nhãn 2 và nhãn 0 (≈ 0 khi lịch độc lập với nhãn nội dung)."""
    mentors = mentor_dicts()
    by_label: dict[int, list[float]] = {0: [], 2: []}
    for e in mentee_dicts():
        for m in mentors:
            if m["domain"] == e["domain"] and draft_label(e, m["key"]) in by_label:
                by_label[draft_label(e, m["key"])].append(availability_overlap(m, e))
    return abs(sum(by_label[2]) / len(by_label[2]) - sum(by_label[0]) / len(by_label[0]))


def draft_label(mentee: dict, mentor_key: str) -> int:
    """Nhãn nháp của người viết bộ dữ liệu: 2 rất phù hợp, 1 phù hợp một phần, 0 không phù hợp."""
    if mentor_key in mentee["strong"]:
        return 2
    if mentor_key in mentee["partial"]:
        return 1
    return 0


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def availability_overlap(mentor: dict, mentee: dict) -> float:
    """
    Tín hiệu "trùng lịch" cho bộ đánh giá offline: tỉ lệ ngày mentee muốn học mà mentor có ít nhất
    một khung rảnh giao với buổi mentee chọn. Mentee không khai báo sở thích => 1.0 cho mọi mentor (trung tính).
    """
    days = mentee["preferred_days"] or list(range(1, 8))
    window = TIME_WINDOWS.get(mentee["preferred_time_of_day"] or "", ("00:00", "24:00"))
    w_start, w_end = _minutes(window[0]), _minutes(window[1])
    if not mentee["preferred_days"] and not mentee["preferred_time_of_day"]:
        return 1.0
    hit = 0
    for d in days:
        if any(day == d and _minutes(s) < w_end and _minutes(e) > w_start for day, s, e in mentor["slots"]):
            hit += 1
    return hit / len(days)


def check_dataset() -> None:
    """Ràng buộc của bộ dữ liệu (chạy trong test): pool > TOP_K/lĩnh vực (re-rank phải chọn lọc, không chỉ hoán vị),
    nhãn trỏ tới mentor cùng lĩnh vực, mỗi mentor có dữ liệu phản hồi."""
    mentors = {m["key"]: m for m in mentor_dicts()}
    assert len(mentors) == len(MENTORS)
    assert set(MEDIAN_RESPONSE_HOURS) == set(mentors)
    for domain in {m["domain"] for m in mentors.values()}:
        assert sum(1 for m in mentors.values() if m["domain"] == domain) > 10, domain
    mentees = mentee_dicts()
    assert len(mentees) == len(MENTEES) + len(HARD_MENTEES)
    assert len({e["key"] for e in mentees}) == len(mentees)
    assert set(EXTRA_LABELS) <= {e["key"] for e in mentees}
    assert schedule_leak() <= MAX_SCHEDULE_LEAK, f"khớp lịch rò rỉ nhãn: {schedule_leak():.3f}"
    for e in mentees:
        assert e["goal_language"] in ("vi", "en")
        assert e["kind"] in ("literal", "synonym", "paraphrase", "crosslang")
        assert e["strong"], e["key"]
        assert not set(e["strong"]) & set(e["partial"]), e["key"]
        for k in e["strong"] + e["partial"]:
            assert mentors[k]["domain"] == e["domain"], (e["key"], k)


def paraphrase_leaks() -> list[tuple[str, str]]:
    """(mentee, kỹ năng) khi mục tiêu của mentee tập paraphrase để lộ tên/đồng nghĩa kỹ năng của mentor strong."""
    from app.services import skill_match  # cần matching-service trên sys.path
    mentors = {m["key"]: m for m in mentor_dicts()}
    leaks = []
    for e in mentee_dicts():
        if e["kind"] != "paraphrase":
            continue
        wanted = skill_match.terms_in_text(e["goal"])
        for k in e["strong"]:
            for s in skill_match.matched_mentor_skills(wanted, e["goal"], mentors[k]["skills"]):
                leaks.append((e["key"], s))
    return leaks
