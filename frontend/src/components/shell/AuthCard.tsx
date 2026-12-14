import type { ReactNode } from "react";
import { ColorIcon, type ColorIconName } from "@/components/ui/ColorIcon";

const PERKS: { icon: ColorIconName; title: string; note: string }[] = [
  { icon: "matching", title: "AI Matching", note: "Gợi ý mentor hợp với mục tiêu của bạn" },
  { icon: "interview", title: "Mentor được xác thực", note: "Qua phỏng vấn AI và quản trị viên duyệt" },
  { icon: "session", title: "Học 1-1 trực tuyến", note: "Đặt lịch, thanh toán và ghi chú sau mỗi phiên" },
];

/** Thẻ biểu mẫu căn giữa cho đăng nhập, đăng ký, khôi phục mật khẩu, xác thực email. */
export default function AuthCard({ title, description, children, footer }: {
  title: ReactNode;
  description?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <div className="auth auth-split">
      <aside className="auth-aside" aria-hidden="true">
        <span className="auth-blob auth-blob-a" />
        <span className="auth-blob auth-blob-b" />
        <div className="auth-aside-brand"><span className="auth-aside-logo">&lt;M/&gt;</span><span>Mentor<b>Hub</b></span></div>
        <div>
          <div className="auth-aside-title">Học lập trình cùng mentor thật sự</div>
          <p className="auth-aside-sub">Tải CV, nói mục tiêu, AI tìm đúng người dẫn đường cho bạn.</p>
        </div>
        <ul>
          {PERKS.map((p) => (
            <li key={p.title}><ColorIcon name={p.icon} size={44} /><span><b>{p.title}</b>{p.note}</span></li>
          ))}
        </ul>
        <div className="auth-aside-chip"><i />Hồ sơ miễn phí · Có buổi thử 15 phút</div>
      </aside>
      <div className="card auth-card">
        <div className="card-body">
          <div>
            <h1 className="auth-title">{title}</h1>
            {description && <p className="mt-1 text-ink-muted">{description}</p>}
          </div>
          {children}
        </div>
        {footer && <div className="card-foot justify-center text-small text-ink-muted">{footer}</div>}
      </div>
    </div>
  );
}
