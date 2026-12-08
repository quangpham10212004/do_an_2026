"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";
import { ArrowRight, Check, Clock, UserRound, Video } from "lucide-react";
import RequireAuth from "@/components/RequireAuth";
import WelcomeAlerts from "@/components/WelcomeAlerts";
import { Avatar, ButtonLink, Progress, StatusBadge } from "@/components/ui";
import { QuickGrid, type QuickItem } from "@/components/ui/ColorIcon";
import WorkspaceHeading from "@/components/shell/WorkspaceHeading";
import { profileApi } from "@/features/profile/api";
import { aiApi } from "@/features/ai/api";
import { verifyApi } from "@/features/verification/api";
import { mentoringApi } from "@/features/mentoring/api";
import MenteeProgress from "@/features/progress/MenteeProgress";
import { formatDateTime } from "@/lib/format";
import { MENTORING_STATUS_LABELS, SESSION_STATUS_LABELS, mentoringTone } from "@/features/mentoring/labels";
import type { CvUploadResult, MenteeProfile, MentorProfile, MentoringRequest, MentoringSession, SessionUser } from "@/types";

interface StepProps {
  done: boolean;
  title: string;
  desc: ReactNode;
  href?: string;
  action?: string;
}

function DashboardPanel({ title, href, action, children, soft = false }: {
  title: string;
  href?: string;
  action?: string;
  children: ReactNode;
  soft?: boolean;
}) {
  return (
    <section className={soft ? "workspace-panel workspace-panel-soft" : "workspace-panel"}>
      <div className="workspace-panel-head">
        <h2>{title}</h2>
        {href && <Link href={href} className="workspace-panel-link">{action}<ArrowRight aria-hidden="true" /></Link>}
      </div>
      {children}
    </section>
  );
}

function Checklist({ steps }: { steps: StepProps[] }) {
  const current = steps.findIndex((step) => !step.done);
  return (
    <DashboardPanel title="Danh sách khởi đầu">
      <ol className="workspace-checklist">
        {steps.map((step, index) => (
          <li key={step.title} data-state={step.done ? "done" : index === current ? "current" : undefined}>
            <span className="workspace-step-number">
              {step.done ? <Check size={15} aria-label="Đã hoàn thành" /> : index + 1}
            </span>
            <div className="min-w-0">
              {step.href ? <Link href={step.href}>{step.title}</Link> : <span>{step.title}</span>}
              <div className="workspace-step-description">{step.desc}</div>
            </div>
          </li>
        ))}
      </ol>
    </DashboardPanel>
  );
}

function UpcomingSessions({ upcoming, isMentor }: { upcoming: MentoringSession[]; isMentor: boolean }) {
  return (
    <DashboardPanel title="Phiên học sắp tới" href="/mentoring/sessions" action="Xem tất cả" soft>
      <ul className="workspace-session-list">
        {upcoming.slice(0, 3).map((session) => (
          <li key={session.id}>
            <div className="workspace-session-top">
              <time dateTime={session.scheduledAt}><Clock aria-hidden="true" />{formatDateTime(session.scheduledAt)}</time>
              <StatusBadge status={session.status} labels={SESSION_STATUS_LABELS} tone={mentoringTone} />
            </div>
            <h3><Link href={`/mentoring/sessions/${session.id}`}>{session.topic || "Phiên mentoring"}</Link></h3>
            <div className="workspace-session-info">
              <span><Video aria-hidden="true" />Trực tuyến · {session.durationMinutes} phút</span>
              <span><UserRound aria-hidden="true" />{isMentor ? session.menteeName : session.mentorName}</span>
            </div>
          </li>
        ))}
      </ul>
    </DashboardPanel>
  );
}

function MentorSummary({ completed, upcoming, pending }: { completed: number; upcoming: number; pending: number }) {
  const items = [
    { value: pending, label: "Yêu cầu chờ phản hồi" },
    { value: upcoming, label: "Phiên sắp tới" },
    { value: completed, label: "Phiên đã dạy" },
  ];
  return (
    <DashboardPanel title="Tổng quan giảng dạy" href="/mentoring/sessions" action="Xem phiên học">
      <dl className="workspace-stat-row">
        {items.map((it) => (
          <div key={it.label}>
            <dd>{it.value}</dd>
            <dt>{it.label}</dt>
          </div>
        ))}
      </dl>
    </DashboardPanel>
  );
}

function NoUpcoming() {
  return (
    <DashboardPanel title="Phiên dạy sắp tới" href="/profile#availability" action="Cập nhật lịch rảnh">
      <p className="workspace-progress-note">Chưa có phiên nào được đặt. Mở thêm khung giờ rảnh để mentee dễ đặt lịch hơn.</p>
    </DashboardPanel>
  );
}

function MentorShortcuts({ userId }: { userId: string }) {
  const links = [
    { href: "/profile#availability", label: "Cập nhật lịch rảnh", note: "Khung giờ mentee có thể đặt" },
    { href: "/earnings", label: "Thu nhập", note: "Doanh thu và yêu cầu rút tiền" },
    { href: `/mentors/${userId}`, label: "Xem hồ sơ công khai", note: "Cách mentee nhìn thấy bạn" },
  ];
  return (
    <DashboardPanel title="Lối tắt">
      <ul className="workspace-link-list">
        {links.map((l) => (
          <li key={l.href}>
            <Link href={l.href}><b>{l.label}</b><span>{l.note}</span><ArrowRight aria-hidden="true" /></Link>
          </li>
        ))}
      </ul>
    </DashboardPanel>
  );
}

function RecentRequests({ requests, isMentor }: { requests: MentoringRequest[]; isMentor: boolean }) {
  const recent = [...requests].sort((a, b) => Date.parse(b.createdAt) - Date.parse(a.createdAt)).slice(0, 3);
  return (
    <DashboardPanel title={isMentor ? "Yêu cầu đã nhận" : "Yêu cầu đã gửi"} href="/mentoring/requests" action="Quản lý">
      <ul className="workspace-request-list">
        {recent.map((request) => {
          const name = isMentor ? request.menteeName : request.mentorName;
          const userId = isMentor ? request.menteeId : request.mentorId;

          return (
            <li key={request.id}>
              <div className="workspace-request-person">
                <Avatar name={name} userId={userId} />
                <div className="min-w-0">
                  <b>{name}</b>
                  <p title={request.goal}>{request.goal}</p>
                </div>
              </div>
              <StatusBadge status={request.status} labels={MENTORING_STATUS_LABELS} tone={mentoringTone} />
            </li>
          );
        })}
      </ul>
    </DashboardPanel>
  );
}

function ProgressSummary({ completed, upcoming }: { completed: number; upcoming: number }) {
  const scheduled = completed + upcoming;
  const percent = scheduled ? Math.round(completed / scheduled * 100) : 0;

  return (
    <DashboardPanel title="Tiến độ học tập" href="#chi-tiet-tien-do" action="Xem chi tiết">
      <div className="workspace-progress-summary">
        <div>
          <strong>{completed}</strong>
          <span>{scheduled ? ` / ${scheduled} phiên đã đặt lịch` : " phiên hoàn thành"}</span>
        </div>
        {scheduled > 0 && <b>{percent}%</b>}
      </div>
      {scheduled > 0 && <Progress value={percent} label="Tỷ lệ hoàn thành trong số các phiên đã đặt lịch" />}
      <p className="workspace-progress-note">
        {scheduled ? `Bạn đã hoàn thành ${completed} phiên học. ${upcoming ? `Còn ${upcoming} phiên sắp tới.` : "Bạn có thể đặt lịch cho phiên tiếp theo."}`
          : "Hoàn thành phiên đầu tiên để xem điểm chuẩn bị và tham gia."}
      </p>
    </DashboardPanel>
  );
}

function quickItems(isMentor: boolean, userId: string): QuickItem[] {
  return isMentor
    ? [
        { href: "/mentoring/requests", label: "Yêu cầu", note: "Mentee gửi tới", icon: "matching" },
        { href: "/mentoring/sessions", label: "Phiên dạy", note: "Lịch và ghi chú", icon: "session" },
        { href: "/profile#availability", label: "Lịch rảnh", note: "Khung giờ đặt", icon: "calendar" },
        { href: "/earnings", label: "Thu nhập", note: "Rút tiền", icon: "wallet" },
        { href: "/messages", label: "Tin nhắn", icon: "chat" },
        { href: `/mentors/${userId}`, label: "Hồ sơ công khai", icon: "profile" },
        { href: "/referral", label: "Giới thiệu", note: "Nhận thưởng", icon: "gift" },
        { href: "/blog", label: "Blog", icon: "book" },
      ]
    : [
        { href: "/matching", label: "AI Matching", note: "Gợi ý mentor", icon: "matching" },
        { href: "/mock-interviews", label: "Phỏng vấn thử", icon: "interview" },
        { href: "/cv-enrichment", label: "CV và mục tiêu", icon: "cv" },
        { href: "/mentoring/sessions", label: "Phiên học", icon: "session" },
        { href: "/wallet", label: "Ví", note: "Nạp và lịch sử", icon: "wallet" },
        { href: "/messages", label: "Tin nhắn", icon: "chat" },
        { href: "/blog", label: "Learning Hub", icon: "book" },
        { href: "/referral", label: "Giới thiệu", note: "Nhận thưởng", icon: "gift" },
      ];
}

function Dashboard({ user }: { user: SessionUser }) {
  const [profile, setProfile] = useState<MentorProfile | MenteeProfile | null | undefined>(undefined);
  const [interviewOpen, setInterviewOpen] = useState(false);
  const [enrichment, setEnrichment] = useState<CvUploadResult | null | undefined>(undefined);
  const [sessions, setSessions] = useState<MentoringSession[]>([]);
  const [requests, setRequests] = useState<MentoringRequest[]>([]);
  const isMentor = user.role === "MENTOR";
  const mentorProfile = profile && "verificationStatus" in profile ? profile : null;

  useEffect(() => {
    const loadProfile: Promise<MentorProfile | MenteeProfile> = isMentor ? profileApi.getMentor(user.userId) : profileApi.getMentee(user.userId);
    loadProfile.then(setProfile).catch(() => setProfile(null));
    if (isMentor) verifyApi.overview().then((o) => setInterviewOpen(o.tracks.some((t) => t.stage === "IN_PROGRESS"))).catch(() => setInterviewOpen(false));
    else aiApi.latestEnrichment(user.userId).then(setEnrichment).catch(() => setEnrichment(null));
    mentoringApi.sessions().then(setSessions).catch(() => {});
    mentoringApi.requests().then(setRequests).catch(() => {});
  }, [user, isMentor]);

  const upcoming = sessions
    .filter((s) => ["PENDING", "CONFIRMED"].includes(s.status) && new Date(s.scheduledAt) > new Date())
    .sort((a, b) => new Date(a.scheduledAt).getTime() - new Date(b.scheduledAt).getTime());
  const pendingRequests = requests.filter((r) => r.status === "PENDING");

  const missing = profile?.completeness?.items.filter((i) => !i.done) ?? [];
  const steps: StepProps[] = isMentor
    ? [
        {
          done: !!profile && missing.length === 0,
          title: "Hoàn thành hồ sơ mentor",
          desc: profile ? (missing.length ? `Hoàn thiện ${profile.completeness?.score}% · còn thiếu ${missing.map((i) => i.label).join(", ")}` : "Đã đầy đủ") : "Chuyên môn, kinh nghiệm, mức phí, sức chứa",
          href: "/profile", action: profile ? "Bổ sung" : "Tạo hồ sơ",
        },
        { done: !!mentorProfile?.availability.length, title: "Khai báo lịch rảnh", desc: "Mentee chỉ đặt được lịch trong khung giờ này", href: "/profile#availability", action: "Cập nhật" },
        {
          done: mentorProfile?.verificationStatus === "APPROVED",
          title: "Vượt qua phỏng vấn xác thực",
          desc: mentorProfile ? <span className="inline-flex items-center gap-2">Trạng thái <StatusBadge status={mentorProfile.verificationStatus} /></span> : "Cần có hồ sơ trước",
          href: "/interview",
          action: interviewOpen ? "Tiếp tục" : "Xem",
        },
      ]
    : [
        {
          // Đủ để mở AI Matching (≥ 50%) là xong bước này; các mục còn lại chỉ giúp gợi ý chính xác hơn.
          done: !!profile && "matchingEnabled" in profile && profile.matchingEnabled,
          title: "Tạo hồ sơ học tập",
          desc: profile ? `Hoàn thiện ${profile.completeness?.score}%${missing.length ? ` · có thể bổ sung: ${missing.map((i) => i.label).join(", ")}` : ""}` : "Lĩnh vực, trình độ, kỹ năng và mục tiêu",
          href: profile ? "/profile" : "/onboarding", action: profile ? "Bổ sung" : "Bắt đầu",
        },
        { done: enrichment?.conversation?.status === "COMPLETED", title: "Tải CV và làm rõ mục tiêu", desc: "Chatbot hỏi thêm dựa trên CV — gợi ý mentor sẽ chính xác hơn", href: "/cv-enrichment", action: "Bắt đầu" },
        { done: requests.length > 0, title: "Gửi yêu cầu tới một mentor", desc: "Chọn trong các mentor AI gợi ý cho bạn", href: "/matching", action: "Xem gợi ý" },
      ];
  const remaining = steps.filter((st) => !st.done).length;
  const next = nextStep();
  const completed = sessions.filter((session) => session.status === "COMPLETED").length;

  /** Một việc quan trọng nhất lúc này — thay cho nhiều nút "Tìm mentor" rải rác. */
  function nextStep(): { title: string; desc: string; href: string; action: string; schedule?: string } | null {
    if (profile === undefined) return null; // đang tải
    const soon = upcoming[0];
    if (soon) {
      const other = isMentor ? soon.menteeName : soon.mentorName;
      return {
        title: "Mở phiên học sắp tới",
        desc: soon.topic ? `${soon.topic} · ${other}` : `Phiên mentoring cùng ${other}`,
        href: `/mentoring/sessions/${soon.id}`,
        action: "Xem phiên",
        schedule: `${formatDateTime(soon.scheduledAt)} · ${soon.durationMinutes} phút`,
      };
    }
    if (isMentor) {
      if (pendingRequests.length) return { title: `${pendingRequests.length} yêu cầu đang chờ bạn`, desc: "Mentee cần phản hồi trong 48 giờ, quá hạn yêu cầu sẽ tự đóng.", href: "/mentoring/requests", action: "Phản hồi ngay" };
      const todo = steps.find((st) => !st.done);
      if (todo?.href) return { title: todo.title, desc: "Hoàn tất để mentee tìm thấy và đặt lịch với bạn.", href: todo.href, action: todo.action || "Tiếp tục" };
      return { title: "Chưa có phiên nào sắp tới", desc: "Mở thêm khung giờ rảnh để mentee dễ đặt lịch hơn.", href: "/profile#availability", action: "Cập nhật lịch rảnh" };
    }
    if (!profile) return { title: "Cho chúng tôi biết bạn muốn học gì", desc: "3 câu hỏi ngắn, sau đó AI gợi ý ngay những mentor hợp với bạn.", href: "/onboarding", action: "Bắt đầu" };
    if (!requests.length) return { title: "Mentor AI gợi ý cho bạn đã sẵn sàng", desc: "Xem 3 mentor phù hợp nhất và gửi yêu cầu tới người bạn thích.", href: "/matching", action: "Xem gợi ý" };
    if (pendingRequests.length) return { title: "Đang chờ mentor phản hồi", desc: `${pendingRequests.length} yêu cầu đang chờ. Mentor thường trả lời trong 48 giờ.`, href: "/mentoring/requests", action: "Xem yêu cầu" };
    return { title: "Đặt lịch phiên học tiếp theo", desc: "Chọn khung giờ rảnh của mentor để tiếp tục lộ trình.", href: "/mentoring/relationships", action: "Đặt lịch" };
  }

  return (
    <>
      <WorkspaceHeading
        dashboard
        roleLabel={isMentor ? "Không gian giảng dạy · Mentor" : "Không gian học tập · Mentee"}
        title={`Xin chào, ${profile?.displayName || user.fullName || user.email}`}
        description={isMentor ? "Lịch dạy, yêu cầu mới và việc cần làm của bạn." : "Lịch học, mentor và tiến độ học tập của bạn."}
      >
        {next && (
          <aside className="workspace-next" aria-label="Hành động đề xuất tiếp theo">
            <span>Đề xuất tiếp theo</span>
            <div>
              <h2>{next.title}</h2>
              <p>{next.desc}</p>
            </div>
            <div className="workspace-next-footer">
              <ButtonLink href={next.href} variant="primary">
                {next.action}<ArrowRight aria-hidden="true" />
              </ButtonLink>
              {next.schedule && <span>{next.schedule}</span>}
            </div>
          </aside>
        )}
      </WorkspaceHeading>

      <div className="workspace-container workspace-content workspace-dashboard">
        <WelcomeAlerts welcome="Chào mừng bạn đến với MentorHub." />
        <QuickGrid items={quickItems(isMentor, user.userId)} />
        <div className="workspace-dashboard-grid">
          <div className="workspace-dashboard-column">
            {!isMentor && profile !== undefined && <ProgressSummary completed={completed} upcoming={upcoming.length} />}
            {isMentor && profile !== undefined && <MentorSummary completed={completed} upcoming={upcoming.length} pending={pendingRequests.length} />}
            {upcoming.length > 0 && <UpcomingSessions upcoming={upcoming} isMentor={isMentor} />}
            {isMentor && profile !== undefined && upcoming.length === 0 && <NoUpcoming />}
            {requests.length > 0 && <RecentRequests requests={requests} isMentor={isMentor} />}
          </div>
          <div className="workspace-dashboard-column">
            {remaining > 0 && <Checklist steps={steps} />}
            {isMentor && <MentorShortcuts userId={user.userId} />}
          </div>
        </div>
        {!isMentor && profile !== undefined && (
          <div id="chi-tiet-tien-do" className="workspace-progress-details">
            <MenteeProgress sessions={sessions} goal={profile && "goal" in profile ? profile.goal : null} />
          </div>
        )}
        {!isMentor && (
          <p className="text-small text-ink-muted">
            Muốn tự chọn mentor? <Link href="/mentors">Xem tất cả mentor</Link>.
          </p>
        )}
      </div>
    </>
  );
}

export default function DashboardPage() {
  return <RequireAuth roles={["MENTEE", "MENTOR"]}>{(user) => <Dashboard user={user} />}</RequireAuth>;
}
