"use client";

import Link from "next/link";
import { useState } from "react";
import { ArrowRight, MessageSquare, Sparkles } from "lucide-react";

const STEPS = [
  { title: "Tạo tài khoản", body: "Đăng ký bằng email, xác thực qua thư là dùng được ngay.", cta: "Đăng ký ngay", href: "/register" },
  { title: "Tải CV hoặc trò chuyện với chatbot", body: "AI đọc kỹ năng, dự án và hỏi thêm để hiểu mục tiêu của bạn.", cta: "Tải CV", href: "/register?role=mentee" },
  { title: "Xem gợi ý mentor", body: "Danh sách xếp hạng kèm điểm phù hợp và lý do cho từng người.", cta: "Thử AI Matching", href: "/matching" },
  { title: "Đặt lịch và trả học phí bằng ví", body: "Chọn khung giờ trống, gửi yêu cầu, mentor xác nhận từng buổi.", cta: "Nạp ví", href: "/wallet" },
  { title: "Học, ghi chú và đánh giá", body: "Vào phòng video, nhận ghi chú sau buổi, theo dõi tiến độ mục tiêu.", cta: "Xem phiên học", href: "/mentoring/sessions" },
];

const RESULTS = [
  { init: "MĐ", name: "Trần Minh Đức", why: "Từng dẫn mentee chuyển từ frontend sang backend", score: "92%", strong: true },
  { init: "TH", name: "Lê Thu Hà", why: "Mạnh về kiến trúc, hợp mục tiêu dài hạn", score: "87%", strong: true },
  { init: "QK", name: "Phạm Quốc Khánh", why: "Giá hợp ngân sách, rảnh nhiều buổi tối", score: "83%", strong: false },
];

const RUBRIC: [string, number][] = [["Kiến thức chuyên môn", 40], ["Chiều sâu", 30], ["Giao tiếp", 15], ["Khả năng hướng dẫn", 15]];

const STATS: [string, string, boolean?][] = [
  ["3", "tính năng AI trong một luồng học"],
  ["5", "chủ đề mỗi buổi phỏng vấn mentor"],
  ["3,5/5", "điểm tối thiểu để mentor được duyệt", true],
  ["0đ", "để tạo hồ sơ và nhận gợi ý"],
];

export default function LandingV3() {
  const [ran, setRan] = useState(true);

  return (
    <div className="lv3">
      <header className="lv3-nav">
        <div className="lv3-wrap lv3-nav-inner">
          <Link href="/" className="lv3-brand" aria-label="MentorHub Trang chủ">
            <span className="lv3-logo" aria-hidden="true">&lt;M/&gt;</span>
            <span>Mentor<b>Hub</b></span>
          </Link>
          <nav className="lv3-links" aria-label="Điều hướng chính">
            <Link href="/mentors">Tìm mentor</Link>
            <Link href="/matching">AI Matching</Link>
            <Link href="/blog">Blog</Link>
            <Link href="/register?role=mentor">Trở thành mentor</Link>
          </nav>
          <div className="lv3-nav-cta">
            <Link href="/login" className="lv3-login">Đăng nhập</Link>
            <Link href="/register" className="lv3-btn lv3-btn-sm">Đăng ký miễn phí</Link>
          </div>
        </div>
      </header>

      <section className="lv3-wrap lv3-hero">
        <span className="lv3-deco lv3-deco-a" aria-hidden="true">{"{ }"}</span>
        <span className="lv3-deco lv3-deco-b" aria-hidden="true">&lt;/&gt;</span>
        <span className="lv3-deco lv3-deco-c" aria-hidden="true">{"//"}</span>
        <div className="lv3-hero-grid">
          <div className="lv3-hero-copy">
            <div className="lv3-eyebrow"><Sparkles aria-hidden="true" />Mentor đã qua phỏng vấn AI, không phải ai cũng được dạy</div>
            <h1>
              Được hướng dẫn bởi các mentor, kỹ sư công nghệ giàu kinh nghiệm,{" "}
              <span className="lv3-underline">
                đúng người
                <svg viewBox="0 0 300 20" preserveAspectRatio="none" aria-hidden="true"><path d="M4 13 C 60 4, 120 4, 170 10 S 260 16, 296 6" /></svg>
              </span>{" "}
              đúng lúc.
            </h1>
            <p className="lv3-lead">Tải CV, nói mục tiêu, AI tìm mentor hợp với bạn và giải thích vì sao. Kẹt ở đâu thì đặt một buổi, học xong là biết mình tiến tới đâu.</p>
            <div className="lv3-actions">
              <Link href="/register?role=mentee" className="lv3-btn lv3-btn-lg">Tìm mentor bằng AI <ArrowRight aria-hidden="true" /></Link>
              <a href="#cac-buoc" className="lv3-btn-ghost">Mình nên bắt đầu thế nào?</a>
            </div>
            <div className="lv3-note">Tạo hồ sơ miễn phí · Trả học phí bằng ví · Có buổi thử 15 phút</div>
          </div>

          <div className="lv3-editor-wrap">
            <div className="lv3-editor">
              <div className="lv3-editor-bar">
                <i /><i /><i className="on" />
                <span className="lv3-file">tim_mentor.ai</span>
                <button type="button" onClick={() => setRan((v) => !v)}>{ran ? "↺ Chạy lại" : "▶ Chạy"}</button>
              </div>
              <div className="lv3-code">
                <span>1</span><span><b>muc_tieu</b> = <em>&quot;Chuyển sang backend Java&quot;</em></span>
                <span>2</span><span><b>lich_ranh</b> = [<em>&quot;T3 tối&quot;</em>, <em>&quot;T5 tối&quot;</em>]</span>
                <span>3</span><span><b>ngan_sach</b> = <em>400_000</em> <u># đ/giờ</u></span>
                <span>4</span><span />
                <span>5</span><span><b>ket_qua</b> = <em>ai_matching</em>(cv, muc_tieu, lich_ranh)</span>
              </div>
              <div className="lv3-result">
                <div className="lv3-result-title">KẾT QUẢ</div>
                {ran ? (
                  <div className="lv3-result-list">
                    {RESULTS.map((r) => (
                      <div key={r.name} className="lv3-result-row">
                        <span className="lv3-av">{r.init}</span>
                        <div><b>{r.name}</b><small>{r.why}</small></div>
                        <span className={r.strong ? "lv3-score is-strong" : "lv3-score"}>{r.score}</span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p>Bấm <b>▶ Chạy</b>, AI sẽ đọc hồ sơ và xếp hạng mentor cho bạn.</p>
                )}
              </div>
            </div>
            <div className="lv3-tip">Mẹo: điểm phù hợp gồm kỹ năng, mục tiêu, lịch rảnh và ngân sách. Điểm nào thấp, AI nói rõ lý do.</div>
          </div>
        </div>
      </section>

      <section className="lv3-stats" aria-label="Con số chính">
        <div className="lv3-wrap lv3-stats-grid">
          {STATS.map(([v, l, hi]) => (
            <div key={l}><b className={hi ? "is-green" : undefined}>{v}</b><span>{l}</span></div>
          ))}
        </div>
      </section>

      <section id="cac-buoc" className="lv3-wrap lv3-steps">
        <div className="lv3-steps-intro">
          <div className="lv3-kicker">Lần đầu tới MentorHub?</div>
          <h2>Bắt đầu trong 5 bước, không cần đoán mò</h2>
          <p>Làm theo thứ tự này là đủ. Bước nào chưa rõ thì nhắn hỏi mentor ngay trong ứng dụng.</p>
          <div className="lv3-callout">
            <span aria-hidden="true"><MessageSquare /></span>
            Chưa có CV? Chatbot hỏi bạn tối đa 4 câu để hiểu mục tiêu, bạn duyệt rồi mới lưu.
          </div>
        </div>
        <ol className="lv3-steps-list">
          {STEPS.map((s, i) => (
            <li key={s.title} className={i === 0 ? "is-first" : undefined}>
              <span className="lv3-num">{i + 1}</span>
              <div>
                <h3>{s.title}</h3>
                <p>{s.body}</p>
                <Link href={s.href}>{s.cta} →</Link>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section id="tinh-nang" className="lv3-wrap lv3-block">
        <div className="lv3-kicker">Ba trợ lý AI</div>
        <h2 className="lv3-h2">Từ CV tới buổi học đầu tiên, AI lo phần khó</h2>
        <div className="lv3-cards">
          <article>
            <div className="lv3-tag">01 / matching</div>
            <h3>AI Matching</h3>
            <p>Lọc mentor đã xác thực và còn chỗ, so độ giống giữa hồ sơ của bạn với từng mentor, rồi xếp hạng kèm lý do.</p>
            <div className="lv3-chips"><span>lọc cứng</span><span>top-K</span><span>xếp hạng lại</span></div>
          </article>
          <article>
            <div className="lv3-tag">02 / interview</div>
            <h3>Phỏng vấn AI cho mentor</h3>
            <p>Mỗi lĩnh vực một buổi tối đa 30 phút, AI vừa nghe vừa hỏi. Chấm theo kiến thức, chiều sâu, giao tiếp và khả năng hướng dẫn.</p>
            <div className="lv3-wave" aria-hidden="true">{[14, 30, 20, 34, 12, 26, 18].map((h, i) => <i key={i} style={{ height: h }} />)}</div>
          </article>
          <article>
            <div className="lv3-tag">03 / cv</div>
            <h3>Đọc CV + chatbot</h3>
            <p>Trích kỹ năng, dự án, học vấn từ file PDF. Chatbot hỏi thêm để chuẩn hoá mục tiêu nghề nghiệp của bạn.</p>
            <div className="lv3-code-chip">kỹ_năng: [Java, React, SQL]</div>
          </article>
        </div>
      </section>

      <section id="vai-tro" className="lv3-wrap lv3-block">
        <div className="lv3-mentor">
          <div>
            <div className="lv3-kicker">Dành cho mentor</div>
            <h2>Bạn giỏi một mảng? Dạy nó, có thu nhập từ kinh nghiệm thật.</h2>
            <p>Chọn tối đa 3 lĩnh vực, phỏng vấn với AI cho từng lĩnh vực. Đạt là xuất hiện trong gợi ý và nhận đặt lịch.</p>
            <Link href="/register?role=mentor" className="lv3-btn lv3-btn-lg">Đăng ký làm mentor →</Link>
          </div>
          <div className="lv3-rubric">
            {RUBRIC.map(([label, w]) => (
              <div key={label}>
                <div className="lv3-rubric-row"><span>{label}</span><b>{w}%</b></div>
                <div className="lv3-bar"><i style={{ width: `${w * 2.5}%` }} /></div>
              </div>
            ))}
            <small>Từ 3,5 đạt · 2,5 đến 3,5 admin xem video · dưới 2,5 thi lại sau 7 ngày</small>
          </div>
        </div>
      </section>

      <section className="lv3-wrap lv3-final">
        <h2>Buổi học đầu tiên bắt đầu từ <span>một hồ sơ</span> tốt.</h2>
        <div className="lv3-actions lv3-center">
          <Link href="/register" className="lv3-btn lv3-btn-lg">Tạo hồ sơ miễn phí →</Link>
          <Link href="/mentors" className="lv3-btn-ghost">Xem danh sách mentor</Link>
        </div>
      </section>

      <footer className="lv3-wrap lv3-footer">
        <span className="lv3-footer-brand">Mentor<b>Hub</b></span>
        <span className="lv3-footer-links"><Link href="/terms">Điều khoản</Link><Link href="/privacy">Quyền riêng tư</Link><Link href="/blog">Blog</Link></span>
        <span>Đồ án tốt nghiệp 2026 · E22CNPM03</span>
      </footer>
    </div>
  );
}
