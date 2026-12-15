import Link from "next/link";
import type { ReactNode } from "react";
import BrandMark from "./BrandMark";

const NAV = [
  // Cùng các mục với thanh điều hướng trang chủ (LandingV3).
  { href: "/mentors", label: "Tìm mentor" },
  { href: "/blog", label: "Blog" },
  { href: "/register?role=mentor", label: "Trở thành mentor" },
  { href: "/login", label: "Đăng nhập" },
];

const FOOTER_GROUPS = [
  {
    title: "Mentee",
    links: [
      { href: "/#vai-tro", label: "Lợi ích" },
      { href: "/#cac-buoc", label: "Cách hoạt động" },
      { href: "/register?role=mentee", label: "Đăng ký" },
    ],
  },
  {
    title: "Mentor",
    links: [
      { href: "/#vai-tro", label: "Lợi ích" },
      { href: "/#tinh-nang", label: "Xác thực mentor" },
      { href: "/register?role=mentor", label: "Đăng ký" },
    ],
  },
  {
    title: "Khác",
    links: [
      { href: "/mentors", label: "Danh sách mentor" },
      { href: "/blog", label: "Blog" },
      { href: "/terms", label: "Điều khoản" },
      { href: "/privacy", label: "Chính sách bảo mật" },
    ],
  },
];

export function SiteNav() {
  return (
    <nav className="site-header" aria-label="Điều hướng chính">
      <Link href="/" className="brand-link" aria-label="MentorHub Trang chủ">
        <BrandMark />
      </Link>
      <div className="nav-menu">
        {NAV.map(({ href, label }) => <Link key={href} href={href} className="nav-link">{label}</Link>)}
        <Link href="/register" className="nav-cta">Đăng ký</Link>
      </div>
    </nav>
  );
}

export function SiteFooter() {
  return (
    <footer className="site-footer">
      <div className="container">
        <div className="footer-grid">
          <div className="footer-brand-col">
            <Link href="/" className="brand-link" aria-label="MentorHub Trang chủ">
              <BrandMark width={48} height={40} />
            </Link>
            <p className="footer-desc">
              MentorHub là cầu nối giữa Mentee và Mentor, giúp trao đổi kiến thức, kỹ năng, và kinh nghiệm.
            </p>
          </div>
          {FOOTER_GROUPS.map(({ title, links }) => (
            <div key={title}>
              <h3 className="footer-col-title">{title}</h3>
              <ul className="footer-links">
                {links.map(({ href, label }) => <li key={label}><Link href={href}>{label}</Link></li>)}
              </ul>
            </div>
          ))}
        </div>

        <div className="footer-bottom">
          <span>© 2026 MentorHub</span>
          <span>Đồ án lớp E22CNPM03 · Phạm Ngọc Quang, Đinh Quyết Thắng, Phạm Ninh Phương Thảo · GVHD Đào Ngọc Phong</span>
        </div>
      </div>
    </footer>
  );
}

export default function PublicShell({ children }: { children: ReactNode }) {
  return (
    <div className="juice-site public-frame">
      <header className="public-banner">
        <div className="container"><SiteNav /></div>
      </header>
      <main className="public-content">{children}</main>
      <SiteFooter />
    </div>
  );
}
