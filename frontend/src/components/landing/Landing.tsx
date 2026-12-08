"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState, type RefObject } from "react";
import { SiteFooter, SiteNav } from "@/components/shell/PublicShell";

const STEPS = [
  { title: "Đăng ký", description: "Chọn vai trò Mentee hoặc Mentor, hoàn tất đăng ký." },
  { title: "Xác định mục tiêu", description: "Mô tả mục tiêu học tập, AI sẽ gợi ý Mentor phù hợp." },
  { title: "Chọn Mentor", description: "Chọn Mentor, đặt lịch, thanh toán." },
  { title: "Bắt đầu học", description: "Ghi chú sau mỗi phiên và theo dõi mục tiêu, việc cần làm cùng Mentor." },
];

const BLOG_POSTS = [
  {
    title: "Sáu tháng học backend: kế hoạch, thất bại và điều đã hiệu quả",
    slug: "sau-thang-hoc-backend-ke-hoach-that-bai-va-dieu-da-hieu-qua",
    image: "blog-goals",
  },
  {
    title: "Tôi đã chọn mentor đầu tiên như thế nào",
    slug: "toi-da-chon-mentor-dau-tien-nhu-the-nao",
    image: "blog-mentor",
  },
  {
    title: "Học công khai: vì sao tôi viết lại mọi thứ mình học",
    slug: "hoc-cong-khai-vi-sao-toi-viet-lai-moi-thu-minh-hoc",
    image: "blog-community",
  },
];

function Steps() {
  const [activeStep, setActiveStep] = useState(1);

  return (
    <ol className="steps-list">
      {STEPS.map(({ title, description }, index) => (
        <li key={title}>
          <button
            type="button"
            className={activeStep === index ? "step-item is-active" : "step-item"}
            aria-pressed={activeStep === index}
            onClick={() => setActiveStep(index)}
          >
            <span className="step-rule" style={{ transitionDelay: `${index * 100}ms` }} aria-hidden="true" />
            <span className="step-circle" aria-hidden="true">{index + 1}</span>
            <span className="step-content">
              <span className="step-label">{title}</span>
              <span className="step-text">{description}</span>
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}

function BlogCards() {
  return (
    <div className="blog-grid">
      {BLOG_POSTS.map(({ title, slug, image }) => (
        <Link key={slug} href={`/blog/${slug}`} className="blog-card">
          <div className="blog-art-frame">
            <Image unoptimized className="blog-art" src={`/landing/${image}.jpg`} alt="" width={336} height={270} />
          </div>
          <span className="blog-tag">Mentee</span>
          <h3 className="blog-title">{title}</h3>
        </Link>
      ))}
    </div>
  );
}

function useLandingMotion(rootRef: RefObject<HTMLDivElement>) {
  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const section = document.getElementById(window.location.hash.slice(1));
    if (section && root.contains(section)) section.scrollIntoView({ behavior: "instant" });
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches || !("IntersectionObserver" in window)) return;

    root.classList.add("js-animate");
    const cards = root.querySelectorAll<HTMLElement>(".reveal-feature");
    cards.forEach((card, index) => { card.style.transitionDelay = `${index * 90}ms`; });
    let progressTimer: number | undefined;
    const reveal: IntersectionObserverCallback = (entries, observer) => {
      entries.forEach(({ isIntersecting, target }) => {
        if (!isIntersecting) return;
        target.classList.add("in-view");
        observer.unobserve(target);
        if (target.classList.contains("session-card")) {
          progressTimer = window.setTimeout(() => target.classList.add("progress-done"), 920);
        }
      });
    };

    const observer = new IntersectionObserver(reveal, { threshold: 0.18 });
    root.querySelectorAll(".reveal-feature, .how-it-works, .session-card, .role-card").forEach((element) => observer.observe(element));
    const bannerObserver = new IntersectionObserver(reveal, { threshold: 0.45 });
    const banner = root.querySelector(".result-banner");
    if (banner) bannerObserver.observe(banner);

    return () => {
      observer.disconnect();
      bannerObserver.disconnect();
      window.clearTimeout(progressTimer);
      root.classList.remove("js-animate");
    };
  }, [rootRef]);
}

export default function Landing() {
  const rootRef = useRef<HTMLDivElement>(null);
  useLandingMotion(rootRef);

  return (
    <div className="juice-site">
      <div className="juice-home" ref={rootRef}>
        <header className="hero">
          <div className="container">
            <SiteNav />

            <div className="hero-body">
              <h1 className="hero-title">
                <span className="hero-line-wrap"><span className="hero-line">Học lập trình</span></span>
                <span className="hero-line-wrap"><span className="hero-line hero-line--2">cùng Mentor</span></span>
              </h1>
              <p className="hero-subtitle">
                Nâng cao kỹ năng lập trình qua việc học hỏi<br />
                từ những Mentor chuyên nghiệp.
              </p>

              <div className="path-cards">
                <a href="#mentee" className="path-card">
                  <span className="path-card-title">Mentee</span>
                  <span className="path-card-desc">Tìm mentor, học lập trình</span>
                  <svg className="path-card-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <line x1="5" y1="12" x2="19" y2="12"/>
                    <polyline points="12 5 19 12 12 19"/>
                  </svg>
                </a>
                <a href="#mentor" className="path-card">
                  <span className="path-card-title">Mentor</span>
                  <span className="path-card-desc">Kiếm tiền, mở rộng mối quan hệ</span>
                  <svg className="path-card-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <line x1="5" y1="12" x2="19" y2="12"/>
                    <polyline points="12 5 19 12 12 19"/>
                  </svg>
                </a>
              </div>
            </div>
          </div>
        </header>

        <main>
          <section id="tinh-nang" className="features">
            <div className="container">
              <h2 className="section-heading">Tính năng nổi bật</h2>
              <p className="features-intro">Nâng cao kỹ năng lập trình từ những Mentor có kinh nghiệm.</p>

              <div className="features-grid">
                <article className="feature-card feature-card--blue reveal-feature">
                  <svg className="feature-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <path d="M16 16l-4-4-4 4"/>
                    <line x1="12" y1="12" x2="12" y2="21"/>
                    <path d="M20.39 18.39A5 5 0 0 0 18 9h-1.26A8 8 0 1 0 3 16.3"/>
                  </svg>
                  <div>
                    <h3 className="feature-title">Tải CV lên</h3>
                    <p className="feature-desc">Trình độ sẽ được phân tích chi tiết.</p>
                  </div>
                </article>

                <article className="feature-card feature-card--peach reveal-feature">
                  <svg className="feature-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <line x1="18" y1="20" x2="18" y2="10"/>
                    <line x1="12" y1="20" x2="12" y2="4"/>
                    <line x1="6" y1="20" x2="6" y2="14"/>
                  </svg>
                  <div>
                    <h3 className="feature-title">AI phân tích</h3>
                    <p className="feature-desc">AI đối chiếu kỹ năng và mục tiêu với hồ sơ mentor, rồi giải thích từng gợi ý.</p>
                  </div>
                </article>

                <article className="feature-card feature-card--mint reveal-feature">
                  <svg className="feature-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <circle cx="9" cy="7" r="3"/>
                    <path d="M3 20v-1a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v1"/>
                    <circle cx="17" cy="8" r="2.5"/>
                    <path d="M16 15h2a3 3 0 0 1 3 3v2"/>
                  </svg>
                  <div>
                    <h3 className="feature-title">Đội ngũ Mentor</h3>
                    <p className="feature-desc">Mentor xác thực chuyên môn qua phỏng vấn AI trực tiếp. Quản trị viên xét duyệt khi cần.</p>
                  </div>
                </article>

                <article className="feature-card feature-card--lavender reveal-feature">
                  <svg className="feature-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <rect x="3" y="4" width={18} height={16} rx="2"/>
                    <polyline points="9 10 7 12 9 14"/>
                    <polyline points="15 10 17 12 15 14"/>
                    <line x1="13" y1="9" x2="11" y2="15"/>
                  </svg>
                  <div>
                    <h3 className="feature-title">Kiến thức chuyên sâu</h3>
                    <p className="feature-desc">Lấy kiến thức chuyên sâu từ những Mentor giàu kinh nghiệm.</p>
                  </div>
                </article>
              </div>

              <article className="feature-card feature-card--butter reveal-feature">
                <svg className="feature-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8v.5z"/>
                </svg>
                <div>
                  <h3 className="feature-title">Học 1-1</h3>
                  <p className="feature-desc">Học trực tiếp cùng Mentor, giải đáp thắc mắc tức thì.</p>
                </div>
              </article>
            </div>
          </section>

          <section className="result-banner" id="ket-qua">
            <svg className="banner-m-mark" viewBox="0 0 430 400" fill="none" aria-hidden="true">
              <path className="banner-m-path" d="M40 350V82C40 58 69 46 86 63L215 196L344 63C361 46 390 58 390 82V350" stroke="#ffffff" strokeWidth="46" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
            <div className="container result-banner-inner">
              <h2 className="result-heading">Đặt mục tiêu, nhận kết quả</h2>
              <p className="result-sub">Nâng cao kỹ năng lập trình từ những Mentor có kinh nghiệm.</p>
            </div>
          </section>

          <section id="cach-hoat-dong" className="how-it-works">
            <div className="container">
              <div className="how-grid">
                <div>
                  <h2 className="section-heading">Cách hoạt động</h2>
                  <Steps />
                </div>

                <aside className="session-card" aria-label="Hồ sơ buổi học minh họa">
                  <div className="session-media">
                    <Image unoptimized
                      className="session-photo"
                      src="/landing/session.jpg"

                      alt="Ảnh minh họa buổi học cùng mentor"
                      width={438}
                      height={437}
                     />
                    <div className="session-overlay">
                      <div className="session-time-pill">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                          <circle cx="12" cy="12" r="10"/>
                          <polyline points="12 6 12 12 16 14"/>
                        </svg>
                        <span>14:00 - 15:00</span>
                      </div>
                      <div className="session-role-badge">
                        <span className="session-mentor-tag">Mentor · Minh họa</span>
                        <span className="session-mentor-title">Học Lập trình</span>
                      </div>
                    </div>
                  </div>

                  <div className="session-body">
                    <div className="session-info-panel">
                      <div className="session-info-row">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                          <polygon points="23 7 16 12 23 17 23 7"/>
                          <rect x="1" y="5" width={15} height={14} rx="2"/>
                        </svg>
                        <span>Trực tuyến</span>
                      </div>
                      <div className="session-info-row">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                          <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/>
                          <circle cx="12" cy="7" r="4"/>
                        </svg>
                        <span>Trần Quốc Bảo</span>
                      </div>
                      <div className="session-info-row">
                        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                          <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/>
                          <circle cx="9" cy="7" r="4"/>
                          <path d="M23 21v-2a4 4 0 0 0-3-3.87"/>
                          <path d="M16 3.13a4 4 0 0 1 0 7.75"/>
                        </svg>
                        <span>Học 1-1</span>
                      </div>
                    </div>

                    <div className="session-footer-row">
                      <div className="avatar-stack" aria-hidden="true">
                        <Image unoptimized className="avatar-img" src="/landing/avatar-one.jpg" alt="" width={40} height={40} />
                        <Image unoptimized className="avatar-img" src="/landing/avatar-two.jpg" alt="" width={40} height={40} />
                      </div>
                      <div className="session-progress-track" aria-label="Tiến độ 60%">
                        <div className="session-progress-fill"></div>
                      </div>
                      <Link href="/register" className="session-detail-link">
                        <span>Đăng ký</span>
                        <svg className="session-detail-arrow" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                          <line x1="5" y1="12" x2="19" y2="12"/>
                          <polyline points="12 5 19 12 12 19"/>
                        </svg>
                      </Link>
                    </div>
                  </div>
                </aside>
              </div>
            </div>
          </section>

          <section id="vai-tro" className="roles">
            <div className="container">
              <h2 className="section-heading">Chọn vai trò phù hợp</h2>
              <div className="roles-grid">
                <Link id="mentee" href="/register?role=mentee" className="role-card" aria-label="Đăng ký làm mentee">
                  <div className="role-badge" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
                      <circle cx="12" cy="12" r="10"/>
                      <polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76"/>
                    </svg>
                  </div>
                  <h3 className="role-title">Mentee</h3>
                  <p className="role-desc">Kiến thức chuyên sâu</p>
                  <ul className="role-list">
                    <li>
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>
                      <span>Học trực tiếp, nhận phản hồi tức thì.</span>
                    </li>
                    <li>
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>
                      <span>Theo dõi mục tiêu, ghi chú và việc cần làm</span>
                    </li>
                    <li>
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>
                      <span>Được hỗ trợ bởi Mentor giàu kinh nghiệm</span>
                    </li>
                  </ul>
                  <p className="role-note">Đăng ký miễn phí, thanh toán theo từng buổi học.</p>
                  <Image unoptimized
                    className="role-portrait"
                    src="/landing/mentee.jpg"

                    alt=""
                    width={70}
                    height={78}
                   />
                </Link>

                <Link id="mentor" href="/register?role=mentor" className="role-card" aria-label="Đăng ký làm mentor">
                  <div className="role-badge" aria-hidden="true">
                    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">
                      <rect x="2" y="7" width={20} height={14} rx="2"/>
                      <path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/>
                    </svg>
                  </div>
                  <h3 className="role-title">Mentor</h3>
                  <p className="role-desc">Kiếm thêm thu nhập</p>
                  <ul className="role-list">
                    <li>
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>
                      <span>Mở rộng mối quan hệ.</span>
                    </li>
                    <li>
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>
                      <span>Lịch linh hoạt</span>
                    </li>
                    <li>
                      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>
                      <span>Nâng cao kỹ năng giảng dạy</span>
                    </li>
                  </ul>
                  <p className="role-note">Tự đặt mức phí, lịch rảnh và xác minh chuyên môn qua phỏng vấn AI trực tiếp.</p>
                  <Image unoptimized
                    className="role-portrait"
                    src="/landing/mentor.jpg"

                    alt=""
                    width={70}
                    height={78}
                   />
                </Link>
              </div>
            </div>
          </section>

          <section id="blog" className="blog">
            <div className="container">
              <div className="blog-header">
                <h2 className="section-heading">Blog</h2>
                <Link href="/blog" className="blog-all-link">
                  <span>Tất cả blog</span>
                  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                    <line x1="5" y1="12" x2="19" y2="12"/>
                    <polyline points="12 5 19 12 12 19"/>
                  </svg>
                </Link>
              </div>

              <BlogCards />
            </div>
          </section>
        </main>
        <SiteFooter />
      </div>
    </div>
  );
}
