"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CalendarDays, UserRound } from "lucide-react";
import { Alert, ButtonLink, Chip, Chips, DescriptionList, Loading, StatusBadge } from "@/components/ui";
import { DomainTag } from "@/components/ui/ColorIcon";
import { LANGUAGE_LABELS, SESSION_TYPE_LABELS, domainLabel, profileApi } from "@/features/profile/api";
import { ProfileHero, ProfilePosts, Section } from "@/features/profile/ProfileParts";
import { DAY_NAMES, formatRate } from "@/lib/format";
import type { MentorProfile } from "@/types";

/** Hồ sơ mentor cho khách: chỉ thông tin công khai; gửi yêu cầu, đặt lịch, đánh giá cần đăng nhập. */
export default function GuestMentorProfile({ id }: { id: string }) {
  const [mentor, setMentor] = useState<MentorProfile | null | undefined>(undefined);

  useEffect(() => {
    profileApi.getMentor(id).then(setMentor).catch(() => setMentor(null));
  }, [id]);

  if (mentor === undefined) return <Loading />;
  if (!mentor) return <Alert action={<ButtonLink href="/mentors" size="sm">Danh sách mentor</ButtonLink>}>Không tìm thấy mentor này.</Alert>;
  const next = `/login?next=${encodeURIComponent(`/mentors/${id}`)}`;

  return (
    <>
      <Link href="/mentors" className="page-header-back">← Danh sách mentor</Link>
      <ProfileHero
        name={mentor.displayName} avatarUrl={mentor.avatarUrl}
        badges={<><StatusBadge status={mentor.verificationStatus} /><DomainTag domain={mentor.domain} label={domainLabel(mentor.domain)} /></>}
        headline={mentor.headline}
        meta={<>{domainLabel(mentor.domain)} · {mentor.yearsExperience} năm kinh nghiệm · {formatRate(mentor.hourlyRate)}</>}
        actions={<>
          <ButtonLink href="/register?role=mentee" variant="primary">Đăng ký để gửi yêu cầu</ButtonLink>
          <ButtonLink href={next}>Đăng nhập</ButtonLink>
        </>}
        tabs={[{ id: "gioi-thieu", label: "Giới thiệu" }, { id: "bai-viet", label: "Bài viết" }, { id: "lich", label: "Lịch rảnh" }]}
        active="gioi-thieu"
      />

      <div className="pf-grid">
        <div className="pf-main">
          <Section id="gioi-thieu" icon={UserRound} title="Giới thiệu">
            <div className="flex flex-col gap-4">
              <p className="prose whitespace-pre-wrap">{mentor.bio}</p>
              <Chips>{mentor.skills.map((s) => <Chip key={s}>{s}</Chip>)}</Chips>
              <DescriptionList items={[
                ["Ngôn ngữ", mentor.languages.map((l) => LANGUAGE_LABELS[l]).join(", ")],
                ["Loại phiên", mentor.sessionTypes.map((t) => SESSION_TYPE_LABELS[t]).join(", ")],
                ["Múi giờ", mentor.timezone],
              ]} />
            </div>
          </Section>
          <ProfilePosts userId={mentor.userId} />
          <Section id="lich" icon={CalendarDays} title="Lịch rảnh hằng tuần">
            {mentor.availability.length === 0 && <p className="text-ink-muted">Mentor chưa khai báo lịch rảnh.</p>}
            {mentor.availability.map((s) => (
              <div key={s.id} className="flex justify-between gap-3 py-1">
                <span>{DAY_NAMES[s.dayOfWeek]}</span>
                <span className="font-mono text-small tabular">{s.startTime.slice(0, 5)} – {s.endTime.slice(0, 5)}</span>
              </div>
            ))}
          </Section>
        </div>
      </div>
    </>
  );
}
