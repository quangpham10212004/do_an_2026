import Link from "next/link";
import type { ReactNode } from "react";

/** Bộ icon minh hoạ hai tông màu của V3. Mỗi icon có nền nhạt cùng tông (xem `.cico`, `.quick-grid` trong styles/quick.css). */
const ICONS: Record<string, { tone: string; svg: ReactNode }> = {
  matching: { tone: "blue", svg: <><circle cx="17" cy="18" r="7" fill="#3B82F6" /><path d="M5 39c0-7 5-11 12-11s12 4 12 11z" fill="#3B82F6" /><circle cx="32" cy="20" r="6" fill="#93C5FD" /><path d="M23 39c1-6 4-9 9-9s9 3 10 9z" fill="#93C5FD" /><path d="M39 3l1.6 4.4L45 9l-4.4 1.6L39 15l-1.6-4.4L33 9l4.4-1.6z" fill="#F5B400" /></> },
  interview: { tone: "purple", svg: <><rect x="17" y="4" width="14" height="25" rx="7" fill="#8B5CF6" /><path d="M11 22a13 13 0 0026 0" stroke="#C4B5FD" strokeWidth="4" fill="none" strokeLinecap="round" /><rect x="22" y="34" width="4" height="6" fill="#C4B5FD" /><rect x="15" y="40" width="18" height="4" rx="2" fill="#8B5CF6" /><rect x="21" y="11" width="6" height="2.6" rx="1.3" fill="#fff" /><rect x="21" y="17" width="6" height="2.6" rx="1.3" fill="#fff" /></> },
  cv: { tone: "orange", svg: <><path d="M10 5h20l9 9v28a2 2 0 01-2 2H10a2 2 0 01-2-2V7a2 2 0 012-2z" fill="#FDBA74" /><path d="M30 5v9h9z" fill="#FF8A3D" /><rect x="13" y="19" width="16" height="3" rx="1.5" fill="#fff" /><rect x="13" y="25" width="11" height="3" rx="1.5" fill="#fff" /><circle cx="34" cy="36" r="9" fill="#FF8A3D" /><path d="M30 36l3 3 5-6" stroke="#fff" strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" /></> },
  session: { tone: "green", svg: <><rect x="3" y="12" width="29" height="25" rx="6" fill="#1BAA4E" /><path d="M32 21l12-6v19l-12-6z" fill="#86D9A4" /><circle cx="17.5" cy="22" r="4.2" fill="#fff" /><path d="M10 33c1-4 4-5.5 7.5-5.5S24 29 25 33z" fill="#fff" /></> },
  wallet: { tone: "yellow", svg: <><path d="M9 14l22-8 3 8z" fill="#FCD34D" /><rect x="4" y="13" width="38" height="28" rx="7" fill="#F5B400" /><rect x="28" y="22" width="16" height="10" rx="5" fill="#FCD34D" /><circle cx="34" cy="27" r="2.6" fill="#fff" /></> },
  chat: { tone: "teal", svg: <><path d="M30 17h12a4 4 0 014 4v13a4 4 0 01-4 4h-2v6l-7-6h-7a4 4 0 01-4-4" fill="#99E6DC" /><path d="M6 8h24a4 4 0 014 4v14a4 4 0 01-4 4H15l-8 7v-7H6a4 4 0 01-4-4V12a4 4 0 014-4z" fill="#14B8A6" /><circle cx="11" cy="19" r="2.4" fill="#fff" /><circle cx="18" cy="19" r="2.4" fill="#fff" /><circle cx="25" cy="19" r="2.4" fill="#fff" /></> },
  calendar: { tone: "pink", svg: <><rect x="5" y="9" width="38" height="34" rx="7" fill="#F9A8D4" /><path d="M5 16a7 7 0 017-7h24a7 7 0 017 7v4H5z" fill="#EC4899" /><rect x="13" y="4" width="4" height="10" rx="2" fill="#EC4899" /><rect x="31" y="4" width="4" height="10" rx="2" fill="#EC4899" /><rect x="12" y="26" width="8" height="7" rx="2" fill="#fff" /><rect x="24" y="26" width="8" height="7" rx="2" fill="#EC4899" /></> },
  star: { tone: "yellow", svg: <><path d="M24 4l6 12.5 13.5 2-9.8 9.5 2.3 13.5L24 35l-12 6.5 2.3-13.5-9.8-9.5 13.5-2z" fill="#F5B400" /><path d="M24 4l6 12.5 13.5 2-9.8 9.5 2.3 13.5L24 35z" fill="#FFCB3D" /></> },
  book: { tone: "blue", svg: <><path d="M3 10c7-3 14-3 21 2v31c-7-5-14-5-21-2z" fill="#3B82F6" /><path d="M45 10c-7-3-14-3-21 2v31c7-5 14-5 21-2z" fill="#93C5FD" /><rect x="8" y="18" width="11" height="2.6" rx="1.3" fill="#fff" /><rect x="8" y="24" width="8" height="2.6" rx="1.3" fill="#fff" /></> },
  gift: { tone: "pink", svg: <><path d="M24 18c-3-9-13-10-13-4 0 3 7 4 13 4zM24 18c3-9 13-10 13-4 0 3-7 4-13 4z" fill="#EC4899" /><rect x="5" y="18" width="38" height="9" rx="3" fill="#EC4899" /><rect x="8" y="27" width="32" height="16" rx="3" fill="#F9A8D4" /><rect x="21" y="18" width="6" height="25" fill="#fff" /></> },
  shield: { tone: "teal", svg: <><path d="M24 4l17 6v12c0 11-7 18-17 22C14 40 7 33 7 22V10z" fill="#14B8A6" /><path d="M24 4l17 6v12c0 11-7 18-17 22z" fill="#5EEAD4" /><path d="M17 23l5 5 9-10" stroke="#fff" strokeWidth="3.2" fill="none" strokeLinecap="round" strokeLinejoin="round" /></> },
  profile: { tone: "green", svg: <><circle cx="24" cy="16" r="9" fill="#1BAA4E" /><path d="M6 43c1-10 8-15 18-15s17 5 18 15z" fill="#86D9A4" /></> },
};

export type ColorIconName = keyof typeof ICONS;

export function ColorIcon({ name, size = 64 }: { name: ColorIconName; size?: number }) {
  const icon = ICONS[name];
  return (
    <span className="cico" data-tone={icon.tone} style={{ width: size, height: size }} aria-hidden="true">
      <svg width={size * 0.56} height={size * 0.56} viewBox="0 0 48 48">{icon.svg}</svg>
    </span>
  );
}

export interface QuickItem { href: string; label: string; note?: string; icon: ColorIconName }

/** Lưới truy cập nhanh kiểu Grab: icon nhiều màu, nhãn và một dòng phụ. */
export function QuickGrid({ title = "Truy cập nhanh", items }: { title?: string; items: QuickItem[] }) {
  return (
    <section className="quick" aria-label={title}>
      <h2>{title}</h2>
      <ul className="quick-grid">
        {items.map((it) => (
          <li key={it.href + it.label}>
            <Link href={it.href}>
              <ColorIcon name={it.icon} />
              <b>{it.label}</b>
              {it.note && <span>{it.note}</span>}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Nhãn lĩnh vực có màu riêng (Backend xanh dương, Frontend cam, Data tím, DevOps ngọc, Mobile hồng, Fullstack xanh lá). */
export function DomainTag({ domain, label }: { domain: string; label: string }) {
  return <span className="dtag" data-d={domain.toLowerCase()}>{label}</span>;
}
