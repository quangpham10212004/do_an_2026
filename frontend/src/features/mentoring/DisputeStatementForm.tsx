"use client";

import { useState } from "react";
import { Alert, Button, Field, Textarea } from "@/components/ui";
import { mentoringApi } from "@/features/mentoring/api";
import { DISPUTE_DESCRIPTION_MAX, DISPUTE_DESCRIPTION_MIN, DISPUTE_MAX_LINKS } from "@/features/mentoring/labels";
import { errorMessage } from "@/lib/api";
import type { MentoringSession } from "@/types";

/** Phiên có tranh chấp đang xử lý để mentee / mentor gửi lời kể hoặc bằng chứng bổ sung. */
export function canSendStatement(s: MentoringSession): boolean {
  return !!s.dispute && s.dispute.status !== "RESOLVED";
}

/**
 * US-32 — lời kể / bằng chứng bổ sung của một bên khi tranh chấp đang xử lý (bên còn lại trình bày, hoặc trả lời yêu cầu bổ sung
 * bằng chứng của quản trị viên). Gửi lại thì ghi đè lần trước; quản trị viên đọc cạnh lời kể của bên mở tranh chấp.
 */
export default function DisputeStatementForm({ session, onDone, onCancel }: {
  session: MentoringSession;
  onDone: (ok: string) => void;
  onCancel: () => void;
}) {
  const [description, setDescription] = useState("");
  const [links, setLinks] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const evidence = links.split("\n").map((l) => l.trim()).filter(Boolean);
  const len = description.trim().length;

  return (
    <form
      className="well flex flex-col gap-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setError("");
        if (!session.dispute) return;
        if (len < DISPUTE_DESCRIPTION_MIN) return setError(`Lời kể cần ít nhất ${DISPUTE_DESCRIPTION_MIN} ký tự.`);
        if (evidence.length > DISPUTE_MAX_LINKS) return setError(`Tối đa ${DISPUTE_MAX_LINKS} link bằng chứng.`);
        if (evidence.some((l) => !l.startsWith("https://"))) return setError("Link bằng chứng phải bắt đầu bằng https://");
        setBusy(true);
        try {
          await mentoringApi.submitDisputeStatement(session.dispute.id, { description: description.trim(), evidenceLinks: evidence });
          onDone("Đã gửi lời kể của bạn cho quản trị viên. Bạn có thể gửi lại để cập nhật trước khi tranh chấp được giải quyết.");
        } catch (err) {
          setError(errorMessage(err));
        } finally {
          setBusy(false);
        }
      }}
    >
      <div>
        <h2 className="text-title-3 font-bold">Gửi lời kể hoặc bằng chứng bổ sung</h2>
        <p className="mt-1 text-small text-ink-muted">Quản trị viên đọc lời kể của cả hai bên cùng nhật ký phòng học trước khi quyết định.</p>
      </div>
      <Alert>{error}</Alert>
      <Field label="Lời kể của bạn" id="stmt-desc" hint={`${len}/${DISPUTE_DESCRIPTION_MAX} ký tự (tối thiểu ${DISPUTE_DESCRIPTION_MIN})`}>
        <Textarea id="stmt-desc" rows={5} maxLength={DISPUTE_DESCRIPTION_MAX} value={description} onChange={(e) => setDescription(e.target.value)} />
      </Field>
      <Field label="Link bằng chứng (không bắt buộc)" id="stmt-links" hint={`Mỗi dòng một link https://, tối đa ${DISPUTE_MAX_LINKS}`}>
        <Textarea id="stmt-links" rows={3} value={links} placeholder="https://drive.google.com/…" onChange={(e) => setLinks(e.target.value)} />
      </Field>
      <div className="flex flex-wrap justify-end gap-2">
        <Button type="button" onClick={onCancel} disabled={busy}>Huỷ</Button>
        <Button type="submit" variant="primary" loading={busy} disabled={len < DISPUTE_DESCRIPTION_MIN}>Gửi lời kể</Button>
      </div>
    </form>
  );
}
