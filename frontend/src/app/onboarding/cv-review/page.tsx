"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import RequireAuth from "@/components/RequireAuth";
import { Alert, ButtonLink, Field, Loading, PageHeader, Select } from "@/components/ui";
import { aiApi } from "@/features/ai/api";
import CvReview, { initialFields } from "@/features/ai/CvReview";
import { onbxApi, type CvInsight } from "@/features/onbx/api";
import { CompletenessChip, CvMissing, CvPrivacyNote, OnbSteps } from "@/features/onbx/components";
import { DOMAINS, profileApi } from "@/features/profile/api";
import { ApiError, errorMessage } from "@/lib/api";
import type { ConfirmedCvFields, Cv, SessionUser } from "@/types";

const STEPS = ["Tải CV", "Kiểm tra thông tin", "Trò chuyện làm rõ mục tiêu", "Gợi ý mentor"];

/** /onboarding/cv-review: kiểm tra những gì AI đọc được từ CV trước khi chatbot bắt đầu. */
function CvReviewScreen({ user }: { user: SessionUser }) {
  const router = useRouter();
  const [cv, setCv] = useState<Cv | null | undefined>(undefined);
  const [insight, setInsight] = useState<CvInsight | null>(null);
  const [needsProfile, setNeedsProfile] = useState(false);
  const [domain, setDomain] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    aiApi.latestEnrichment(user.userId)
      .then((r) => {
        if (!r || r.conversation) { router.replace("/cv-enrichment"); return; }
        setCv(r.cv);
        onbxApi.completeness(r.cv.id).then(setInsight).catch(() => undefined);
      })
      .catch(() => router.replace("/cv-enrichment"));
  }, [user, router]);

  useEffect(() => {
    let active = true;
    profileApi.getMentee(user.userId).catch((e: unknown) => {
      if (active && e instanceof ApiError && e.status === 404 && e.code === "PROFILE_NOT_FOUND") {
        setNeedsProfile(true);
      }
    });
    return () => { active = false; };
  }, [user.userId]);

  async function confirm(fields: ConfirmedCvFields) {
    if (!cv) return;
    setBusy(true);
    setError("");
    try {
      await aiApi.confirmCvFields(cv.id, fields);
      if (needsProfile) {
        await profileApi.initializeMentee(user.userId, {
          displayName: user.fullName?.trim() || user.email.split("@")[0],
          domain,
        });
        setNeedsProfile(false);
      }
      await aiApi.startEnrichment(cv.id);
      router.push("/cv-enrichment");
    } catch (e) {
      if (e instanceof ApiError && e.status === 400 && e.code === "PROFILE_REQUIRED") {
        setNeedsProfile(true);
      } else {
        setError(errorMessage(e));
      }
      setBusy(false);
    }
  }

  if (!cv) return <Loading />;
  return (
    <div className="mx-auto max-w-[820px]">
      <OnbSteps current={1} labels={STEPS} />
      <PageHeader
        title="Đây là những gì AI hiểu từ CV của bạn"
        description="Sửa lại nếu chưa đúng. Bạn có thể thêm hoặc xoá bất kỳ mục nào."
        actions={insight ? <CompletenessChip percent={insight.percent} /> : undefined}
      />
      <div className="flex flex-col gap-4">
        <Alert>{error}</Alert>
        <CvMissing insight={insight} />
        <CvReview key={cv.id} cv={cv} busy={busy} onConfirm={confirm} footerExtra={needsProfile && (
          <Field id="cv-domain" label="Lĩnh vực bạn muốn học" required>
            <Select id="cv-domain" value={domain} onChange={(e) => setDomain(e.target.value)} required disabled={busy}>
              <option value="" disabled>Chọn lĩnh vực</option>
              {DOMAINS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
            </Select>
          </Field>
        )} />
        <CvPrivacyNote />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <ButtonLink href="/cv-enrichment?new=1">Thay CV khác</ButtonLink>
          <Link href="/onboarding/manual" className="inline-flex min-h-11 items-center text-small font-semibold">Điền thủ công thay vì dùng CV</Link>
        </div>
      </div>
    </div>
  );
}

export default function CvReviewPage() {
  return <RequireAuth roles={["MENTEE"]}>{(user) => <CvReviewScreen user={user} />}</RequireAuth>;
}
