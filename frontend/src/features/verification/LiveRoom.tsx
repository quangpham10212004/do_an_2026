"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Bot, LogOut, Mic, RotateCcw, Send, SkipForward, Video, VideoOff, Volume2, VolumeX, WifiOff } from "lucide-react";
import { Alert, Button, ButtonLink, Checkbox, Loading } from "@/components/ui";
import { ApiError, errorMessage } from "@/lib/api";
import type { VerifyAnswerInput, VerifyInterview, VerifyTabAwayInput } from "@/types/verification";
import { verifyApi } from "./api";
import { mediaErrorText } from "./DeviceCheck";
import { confirmedAnswer, LiveTranscript, openLiveVoice, recordAnswer, spokenLine, type LiveVoiceEvent } from "./liveVoice";
import { clock, shortDateTime, timeLeft } from "./utils";

type Stage = "loading" | "prepare" | "live" | "expired" | "gone";
type Phase = "connecting" | "conversation" | "saving" | "retry" | "complete" | "submitting" | "disconnected";
type TabAwayReport = { interviewId: string; event: VerifyTabAwayInput; sending?: boolean };

const lastAi = (iv: VerifyInterview) => [...iv.turns].reverse().find((turn) => turn.role === "ai")?.text;
const connectionLost = "Đã mất kết nối giọng nói. Bạn có thể kết nối lại từ câu hỏi chưa gửi.";

export default function LiveRoom() {
  const router = useRouter();
  const [stage, setStage] = useState<Stage>("loading");
  const [iv, setIv] = useState<VerifyInterview | null>(null);
  const [phase, setPhase] = useState<Phase>("connecting");
  const [error, setError] = useState("");
  const [prepError, setPrepError] = useState("");
  const [remaining, setRemaining] = useState(0);
  const [transcript, setTranscript] = useState("");
  const [caption, setCaption] = useState("");
  const [consent, setConsent] = useState(false);
  const [hasCamera, setHasCamera] = useState(false);
  const [recording, setRecording] = useState(false);
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [muted, setMuted] = useState(false);
  const [online, setOnline] = useState(true);
  const [showTabReminder, setShowTabReminder] = useState(false);

  const interviewRef = useRef<VerifyInterview | null>(null);
  const phaseRef = useRef<Phase>("connecting");
  const remainingRef = useRef(0);
  const runRef = useRef(0);
  const videoRef = useRef<HTMLVideoElement>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const voiceRef = useRef<ReturnType<typeof openLiveVoice> | null>(null);
  const captureRef = useRef<{
    startedAt: number;
    media: ReturnType<typeof recordAnswer>;
    transcript: LiveTranscript;
    spokenCandidate: LiveTranscript;
    spokenAssistant: LiveTranscript;
    afterMs: number;
  } | null>(null);
  const captionsRef = useRef(new LiveTranscript());
  const latestMs = useRef(0);
  const pendingRef = useRef<{ answer: VerifyAnswerInput; delegationId: string | null; timedOut: boolean } | null>(null);
  const postingRef = useRef(false);
  const tabAwayRef = useRef<{ startedAt: number; report: TabAwayReport } | null>(null);
  const tabReportsRef = useRef(new Map<string, TabAwayReport>());
  const logRef = useRef<HTMLDivElement>(null);

  function changePhase(next: Phase) {
    phaseRef.current = next;
    setPhase(next);
  }

  const updateInterview = useCallback((next: VerifyInterview) => {
    interviewRef.current = next;
    setIv(next);
  }, []);

  const updateRemaining = useCallback((seconds: number) => {
    remainingRef.current = seconds;
    setRemaining(seconds);
  }, []);

  const stopMedia = useCallback(() => {
    voiceRef.current?.close();
    voiceRef.current = null;
    captureRef.current?.media?.discard();
    captureRef.current = null;
    streamRef.current?.getTracks().forEach((track) => track.stop());
    streamRef.current = null;
  }, []);

  const sendTabAwayReports = useCallback((report?: TabAwayReport) => {
    const queue = tabReportsRef.current;
    if (report) queue.set(report.event.id, report);
    for (const [id, pending] of queue) {
      if (pending.sending) continue;
      pending.sending = true;
      void verifyApi.tabAway(pending.interviewId, pending.event).then(() => {
        if (queue.get(id) === pending) queue.delete(id);
      }).catch((error) => {
        pending.sending = false;
        if (error instanceof ApiError && error.status < 500 && error.status !== 429 && queue.get(id) === pending) {
          queue.delete(id);
        }
      });
    }
  }, []);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("id");
    if (!id) { setStage("gone"); return; }
    let active = true;
    verifyApi.interview(id).then((data) => {
      if (!active) return;
      updateInterview(data);
      updateRemaining(data.remainingSeconds);
      setStage(data.status === "EXPIRED" ? "expired" : data.status === "SUBMITTED" ? "gone" : "prepare");
    }).catch((e) => {
      if (!active) return;
      if (!(e instanceof ApiError && (e.status === 404 || e.status === 410))) setError(errorMessage(e));
      setStage("gone");
    });
    return () => { active = false; runRef.current += 1; stopMedia(); };
  }, [stopMedia, updateInterview, updateRemaining]);

  function startCapture() {
    captureRef.current?.media?.discard();
    const stream = streamRef.current;
    const media = stream ? recordAnswer(stream) : null;
    captureRef.current = {
      startedAt: performance.now(), media, transcript: new LiveTranscript(), afterMs: latestMs.current,
      spokenCandidate: new LiveTranscript(), spokenAssistant: new LiveTranscript(),
    };
    setTranscript("");
    setRecording(!!media);
  }

  function loseConnection(message: string) {
    voiceRef.current?.close();
    voiceRef.current = null;
    setError(message);
    if (phaseRef.current === "saving" && captureRef.current) return;
    stopMedia();
    setRecording(false);
    if (phaseRef.current === "connecting" || phaseRef.current === "conversation") changePhase("disconnected");
  }

  function receive(event: LiveVoiceEvent, handledDelegations: Set<string>) {
    if (event.type === "session.started") {
      startCapture();
      changePhase("conversation");
      return;
    }
    if (event.type === "session.input_transcript.delta" || event.type === "session.output_transcript.delta") {
      latestMs.current = Math.max(latestMs.current, event.end_ms);
      const capture = captureRef.current;
      if (event.type === "session.output_transcript.delta") {
        captionsRef.current.append(event);
        setCaption(captionsRef.current.text.slice(-900));
        if (capture && event.end_ms > capture.afterMs) capture.spokenAssistant.append(event);
      } else if (capture && event.end_ms > capture.afterMs) {
        capture.spokenCandidate.append(event);
        capture.transcript.append(event);
        setTranscript(capture.transcript.text);
      }
      return;
    }
    if (event.type === "session.delegation.created" && event.delegation.target === "client") {
      const id = event.delegation.id;
      if (handledDelegations.has(id)) return;
      handledDelegations.add(id);
      voiceRef.current?.send("session.thinking.append", "", id);
      if (phaseRef.current === "conversation" && captureRef.current && event.offset_ms >= captureRef.current.afterMs) {
        void saveAnswer({ delegation: { id, offsetMs: event.offset_ms } });
      }
      return;
    }
    if (event.type === "error") {
      loseConnection(connectionLost);
    }
  }

  async function enter() {
    const current = interviewRef.current;
    if (!current || phaseRef.current === "saving") return;
    stopMedia();
    const run = ++runRef.current;
    setPrepError("");
    setError("");
    setAudioBlocked(false);
    setMuted(false);
    setCaption("");
    changePhase("connecting");
    setStage("live");
    let next = current;
    try {
      next = await verifyApi.interview(current.id);
      if (run !== runRef.current) return;
      updateInterview(next);
      updateRemaining(Math.min(remainingRef.current, next.remainingSeconds));
    } catch (e) {
      if (run === runRef.current) loseConnection(errorMessage(e));
      return;
    }
    if (next.status !== "IN_PROGRESS") {
      setStage(next.status === "EXPIRED" ? "expired" : "gone");
      return;
    }
    if (!next.question || remainingRef.current <= 0) {
      changePhase("complete");
      return;
    }

    let stream: MediaStream;
    const audio = { echoCancellation: true, noiseSuppression: true };
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio, video: { facingMode: "user" } });
    } catch (cameraError) {
      if (run !== runRef.current) return;
      try {
        stream = await navigator.mediaDevices.getUserMedia({ audio });
        if (run === runRef.current) setPrepError(`Chưa bật được camera. ${mediaErrorText(cameraError)}`);
      } catch (e) {
        if (run === runRef.current) loseConnection(mediaErrorText(e));
        return;
      }
    }
    if (run !== runRef.current) {
      stream.getTracks().forEach((track) => track.stop());
      return;
    }
    streamRef.current = stream;
    setHasCamera(stream.getVideoTracks().length > 0);
    latestMs.current = 0;
    captionsRef.current = new LiveTranscript();
    setTranscript("");
    const questionId = next.question.id;
    const handledDelegations = new Set<string>();
    try {
      const mic = stream.getAudioTracks()[0];
      if (!mic) throw new Error("Không tìm thấy micro để kết nối.");
      const connection = openLiveVoice(
        mic,
        (next.topicIndex === 0 && !next.question.parentQuestionId ? lastAi(next) : null) ?? next.question.text,
        (offer) => verifyApi.connectVoice(next.id, questionId, offer, consent),
        (event) => { if (voiceRef.current === connection) receive(event, handledDelegations); },
        () => { if (voiceRef.current === connection) loseConnection(connectionLost); },
        (blocked) => { if (voiceRef.current === connection) setAudioBlocked(blocked); },
      );
      voiceRef.current = connection;
      await connection.negotiate();
    } catch (e) {
      if (run === runRef.current) loseConnection(errorMessage(e));
    }
  }

  useEffect(() => {
    if (stage !== "live" || !hasCamera || !videoRef.current) return;
    videoRef.current.srcObject = streamRef.current;
    void videoRef.current.play().catch(() => {});
  }, [stage, hasCamera, phase]);

  async function submitAll() {
    const current = interviewRef.current;
    if (!current || phaseRef.current === "submitting") return;
    const run = runRef.current;
    changePhase("submitting");
    stopMedia();
    setError("");
    try {
      const result = await verifyApi.submit(current.id);
      if (run === runRef.current) router.replace(`/interview/result?id=${encodeURIComponent(result.id)}`);
    } catch (e) {
      if (run !== runRef.current) return;
      setError(errorMessage(e));
      changePhase("complete");
    }
  }

  function readLine(line: string, delegationId: string | null) {
    const connection = voiceRef.current;
    if (!connection) return false;
    captionsRef.current = new LiveTranscript();
    setCaption("");
    return !!connection.send("session.instructions.append", spokenLine(line), delegationId);
  }

  async function postAnswer() {
    const pending = pendingRef.current;
    const current = interviewRef.current;
    if (!pending || !current || postingRef.current) return;
    postingRef.current = true;
    const run = runRef.current;
    changePhase("saving");
    setError("");
    try {
      let next;
      try {
        next = await verifyApi.answer(current.id, pending.answer);
      } catch (e) {
        // Nếu phản hồi bị mất sau khi lưu, đọc trạng thái mới thay vì lưu câu trả lời lần nữa.
        if (!(e instanceof ApiError && e.code === "QUESTION_MISMATCH")) throw e;
        next = await verifyApi.interview(current.id);
        if (next.status !== "IN_PROGRESS" || next.question?.id === pending.answer.questionId) throw e;
      }
      if (run !== runRef.current) return;
      pendingRef.current = null;
      updateInterview(next);
      updateRemaining(Math.min(remainingRef.current, next.remainingSeconds));
      if (pending.timedOut || remainingRef.current <= 0) {
        await submitAll();
      } else if (!next.question) {
        streamRef.current?.getAudioTracks().forEach((track) => { track.enabled = false; });
        const line = lastAi(next);
        if (!line || !readLine(line, pending.delegationId)) stopMedia();
        changePhase("complete");
      } else if (readLine(lastAi(next) ?? next.question.text, pending.delegationId)) {
        startCapture();
        changePhase("conversation");
      } else {
        loseConnection(connectionLost);
        stopMedia();
        changePhase("disconnected");
      }
    } catch (e) {
      if (run !== runRef.current) return;
      setError(errorMessage(e));
      changePhase("retry");
    } finally {
      postingRef.current = false;
    }
  }

  async function saveAnswer({ delegation, timedOut = false, skipped = false }: {
    delegation?: { id: string; offsetMs: number }; timedOut?: boolean; skipped?: boolean;
  } = {}) {
    const current = interviewRef.current;
    const capture = captureRef.current;
    if (phaseRef.current !== "conversation" || !current?.question || !capture) return;
    const run = runRef.current;
    changePhase("saving");
    // Live gửi từng phần bản chép lời, kể cả phần cuối có thể đến sau sự kiện uỷ quyền.
    if (!skipped) {
      await new Promise((resolve) => setTimeout(resolve, 900));
      if (run !== runRef.current) return;
    }
    const draft = capture.transcript.text.trim();
    const spoken = delegation
      ? capture.spokenCandidate.turnForDelegation(capture.spokenAssistant, delegation.offsetMs, capture.transcript)
      : null;
    if (delegation && !spoken) {
      if (voiceRef.current) {
        voiceRef.current.send("session.thinking.append", "Ứng dụng chưa nhận được yêu cầu kết thúc hoặc bỏ qua rõ ràng. Hãy chờ ứng viên nói tiếp. Nếu câu trả lời có vẻ đã kết thúc và ý định vẫn chưa rõ, chỉ hỏi xác nhận nếu chưa hỏi.", delegation.id);
        changePhase("conversation");
      } else {
        stopMedia();
        setRecording(false);
        changePhase("disconnected");
      }
      return;
    }
    captureRef.current = null;
    setRecording(false);
    const skipQuestion = skipped || spoken?.action === "skip";
    if (skipQuestion) capture.media?.discard();
    const media = skipQuestion ? null : await capture.media?.stop();
    if (run !== runRef.current) return;
    const answerText = spoken?.action === "submit" ? spoken.transcript : confirmedAnswer(draft) ?? draft;
    const answer = {
      questionId: current.question.id, transcript: skipQuestion ? "" : answerText, media, skipped: skipQuestion,
      durationSeconds: Math.max(1, (performance.now() - capture.startedAt) / 1000),
      remainingSeconds: remainingRef.current,
      responsePauses: capture.spokenCandidate.responsePauses(capture.spokenAssistant),
    };
    pendingRef.current = { answer, delegationId: delegation?.id ?? null, timedOut };
    await postAnswer();
  }

  const clockRunning = stage === "live" && (phase === "conversation" || phase === "saving") && online && !!voiceRef.current;
  useEffect(() => {
    if (!clockRunning) return;
    const startedAt = Date.now();
    const initial = remainingRef.current;
    const tick = setInterval(() => {
      updateRemaining(Math.max(0, Math.min(remainingRef.current, initial - Math.floor((Date.now() - startedAt) / 1000))));
    }, 250);
    const heartbeat = setInterval(() => {
      const id = interviewRef.current?.id;
      if (id) void verifyApi.heartbeat(id, remainingRef.current).catch(() => {});
      sendTabAwayReports();
    }, 15_000);
    return () => { clearInterval(tick); clearInterval(heartbeat); };
  }, [clockRunning, sendTabAwayReports, updateRemaining]);

  useEffect(() => {
    if (stage !== "live") return;
    function onVisibility() {
      const at = performance.now();
      if (document.hidden) {
        const current = interviewRef.current;
        const capture = captureRef.current;
        if (!current?.question || !capture || tabAwayRef.current) return;
        const report = { interviewId: current.id, event: {
          id: crypto.randomUUID(), questionId: current.question.id,
          answerOffsetMs: Math.min(1_800_000, Math.round(at - capture.startedAt)),
        } };
        tabAwayRef.current = { startedAt: at, report };
        sendTabAwayReports(report);
      } else if (tabAwayRef.current) {
        const { startedAt, report } = tabAwayRef.current;
        tabAwayRef.current = null;
        const durationMs = Math.min(86_400_000, Math.round(at - startedAt));
        sendTabAwayReports({ ...report, event: { ...report.event, durationMs } });
        if (phaseRef.current === "conversation") setShowTabReminder(true);
      }
    }
    document.addEventListener("visibilitychange", onVisibility);
    onVisibility();
    return () => document.removeEventListener("visibilitychange", onVisibility);
  }, [phase, sendTabAwayReports, stage]);

  useEffect(() => {
    if (online) sendTabAwayReports();
  }, [online, sendTabAwayReports]);

  useEffect(() => {
    if (!showTabReminder) return;
    const timer = setTimeout(() => setShowTabReminder(false), 6000);
    return () => clearTimeout(timer);
  }, [showTabReminder]);

  const finishAtDeadline = useRef<() => void>(() => {});
  finishAtDeadline.current = () => {
    if (captureRef.current) void saveAnswer({ timedOut: true });
    else void submitAll();
  };
  useEffect(() => {
    if (stage === "live" && phase === "conversation" && remaining <= 0) finishAtDeadline.current();
  }, [stage, phase, remaining]);

  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => { window.removeEventListener("online", update); window.removeEventListener("offline", update); };
  }, []);

  useEffect(() => {
    if (stage !== "live") return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); e.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [stage]);

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight });
  }, [iv?.turns.length]);

  function leave() {
    runRef.current += 1;
    stopMedia();
    if (stage === "live" && interviewRef.current) {
      void verifyApi.heartbeat(interviewRef.current.id, remainingRef.current).catch(() => {});
    }
    router.push("/interview");
  }

  if (stage === "loading") return <Loading />;
  if (stage === "gone") {
    return (
      <div className="vf-narrow">
        <Alert tone={error ? "danger" : "info"} title={error ? undefined : "Không tìm thấy buổi phỏng vấn đang mở"} action={<ButtonLink href="/interview" size="sm">Về trang xác thực</ButtonLink>}>
          {error || "Buổi phỏng vấn đã nộp hoặc không còn hiệu lực. Bạn có thể xem kết quả ở trang xác thực."}
        </Alert>
      </div>
    );
  }
  if (!iv) return <Loading />;
  if (stage === "expired") {
    return (
      <div className="vf-narrow">
        <div className="vf-card" data-tone="danger">
          <h2>Buổi phỏng vấn đã quá hạn</h2>
          <p className="mt-2 text-small text-ink-muted">Hạn tiếp tục là {shortDateTime(iv.resumeDeadline)}. Lượt này tính là không hoàn thành, bạn có thể bắt đầu lại ở trang xác thực.</p>
          <ButtonLink href="/interview" variant="primary" size="lg" block className="mt-4">Về trang xác thực</ButtonLink>
        </div>
      </div>
    );
  }

  const question = iv.question;
  const total = iv.topics.length;
  if (stage === "prepare") {
    const resumed = iv.turns.some((turn) => turn.role === "mentor");
    return (
      <div className="vf-narrow">
        <div className="vf-card" data-tone="accent">
          <h2>{resumed ? "Tiếp tục buổi phỏng vấn" : "Sẵn sàng vào phòng phỏng vấn"} · {iv.domain}</h2>
          <p className="mt-2 text-small leading-relaxed text-ink-muted">
            {resumed
              ? `Các câu đã gửi được giữ nguyên. Hạn tiếp tục còn ${timeLeft(iv.resumeDeadline)}.`
              : "AI sẽ hỏi bằng tiếng Việt. Bạn có thể trả lời hoặc nhờ AI nhắc lại ngay trong cuộc trò chuyện."}
          </p>
          <ul className="vf-list">
            <li>Còn lại {clock(iv.remainingSeconds)} cho cả buổi.</li>
            <li>Dùng tai nghe và ngồi nơi đủ sáng để ghi hình câu trả lời.</li>
            <li>Nói “Em trả lời xong rồi” hoặc bấm Gửi câu trả lời. Để chuyển chủ đề, nói “Cho em qua câu này” hoặc bấm Bỏ qua câu này.</li>
            <li>Hệ thống ghi lại thời gian rời tab khi trả lời để quản trị viên xem lại.</li>
          </ul>
          {question && iv.remainingSeconds > 0 && <Checkbox
            label="Tôi đồng ý để OpenAI (Mỹ) xử lý âm thanh và bản chép lời buổi phỏng vấn."
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />}
          <Button variant="primary" size="lg" block icon={Video} className="mt-4"
            disabled={!!question && iv.remainingSeconds > 0 && !consent} onClick={() => void enter()}>
            {question && iv.remainingSeconds > 0 ? "Cấp quyền và vào phòng" : "Tiếp tục nộp bài"}
          </Button>
          <Button variant="ghost" block className="mt-2" onClick={leave}>Để sau</Button>
        </div>
      </div>
    );
  }

  const statusText = {
    connecting: "Đang kết nối…",
    conversation: recording ? "Đang ghi" : "Đang phỏng vấn",
    saving: "Đang lưu câu trả lời…",
    retry: "Gửi lỗi",
    complete: "Sẵn sàng nộp bài",
    submitting: "Đang nộp bài…",
    disconnected: "Mất kết nối",
  }[phase];
  const canSend = !!transcript.trim() || (recording && performance.now() - (captureRef.current?.startedAt ?? Infinity) >= 3000);

  return (
    <div className="vf-live">
      <div className="vf-live-bar">
        <div className="min-w-0">
          <div className="vf-live-title">Phỏng vấn AI · {iv.domain}</div>
          <div className="vf-live-sub">{question ? `Chủ đề ${iv.topicIndex + 1}/${total} · ${question.topic}` : "Đã hết câu hỏi"}
            {question?.parentQuestionId && " · Câu hỏi đào sâu"}
          </div>
        </div>
        <div className="vf-live-meta">
          <span className="vf-live-pill" data-tone={recording ? "rec" : undefined}><span className="vf-rec-dot" aria-hidden="true" />{statusText}</span>
          <span className="vf-live-pill" data-tone={remaining < 300 ? "warn" : undefined} role="timer" aria-label="Thời gian còn lại">{clock(remaining)}</span>
          <Button size="sm" variant="ghost" icon={LogOut} onClick={leave} className="vf-live-leave">Thoát tạm</Button>
        </div>
      </div>

      {!online && <div className="vf-live-banner" role="status"><WifiOff aria-hidden="true" /> Mất kết nối. Bạn có thể tiếp tục trong {timeLeft(iv.resumeDeadline)} nữa.</div>}
      {showTabReminder && <p className="vf-live-banner" role="status">Hãy ở lại tab phỏng vấn khi đang trả lời.</p>}
      {error && <div className="mt-3"><Alert tone="danger">{error}</Alert></div>}
      {prepError && <div className="mt-3"><Alert tone="warning">{prepError}</Alert></div>}

      <div className="vf-live-grid">
        <section className="vf-live-stage" aria-label="Phòng phỏng vấn">
          <div className="vf-ai">
            <div className="vf-ai-avatar" aria-hidden="true"><Bot /></div>
            <div className="vf-ai-name">Người phỏng vấn AI</div>
            <p className="vf-ai-line">{caption || question?.text || lastAi(iv)}</p>
            {audioBlocked && <Button size="sm" icon={Volume2} onClick={() => voiceRef.current?.play()}>Bật âm thanh AI</Button>}
          </div>
          <div className="vf-me" data-recording={recording}>
            {hasCamera ? <video ref={videoRef} muted playsInline aria-label="Hình của bạn" /> : <div className="vf-me-off"><VideoOff aria-hidden="true" /><span>Không có camera</span></div>}
            <div className="vf-me-badge"><Mic aria-hidden="true" /> Bạn</div>
          </div>
        </section>

        <aside className="vf-live-side">
          <ol className="vf-topics" aria-label="Các chủ đề">
            {iv.topics.map((topic, i) => {
              const state = !question || i < iv.topicIndex ? "done" : i === iv.topicIndex ? "current" : "todo";
              return <li key={topic} data-state={state} aria-current={state === "current" ? "step" : undefined}>{topic}</li>;
            })}
          </ol>
          <div className="vf-log" ref={logRef} aria-label="Nội dung cuộc phỏng vấn">
            {iv.turns.map((turn) => (
              <div key={turn.id} className="vf-msg" data-role={turn.role === "mentor" ? "user" : "ai"}>
                <div className="vf-bubble">{turn.text}</div>
              </div>
            ))}
          </div>
          {question && (phase === "conversation" || phase === "saving") && (
            <label className="vf-answer">
              <span>Bản chép lời câu trả lời</span>
              <textarea rows={3} maxLength={8000} value={transcript} disabled={phase !== "conversation"}
                onChange={(e) => { captureRef.current?.transcript.edit(e.target.value); setTranscript(e.target.value); }}
                placeholder="Bạn nói, nội dung sẽ hiện ở đây" />
            </label>
          )}
        </aside>
      </div>

      <div className="vf-live-controls">
        {phase === "conversation" && question && <>
          <Button icon={RotateCcw} onClick={() => readLine(question.text, null)}>Nhắc lại câu hỏi</Button>
          <Button icon={muted ? Volume2 : VolumeX} aria-pressed={muted} onClick={() => {
            voiceRef.current?.mute(!muted);
            setMuted(!muted);
          }}>{muted ? "Bật tiếng AI" : "Tắt tiếng AI"}</Button>
          <Button icon={RotateCcw} onClick={() => {
            if (readLine(`Mời bạn trả lời lại từ đầu. ${question.text}`, null)) startCapture();
          }}>Trả lời lại</Button>
        </>}
        <span className="flex-1" />
        {phase === "connecting" && <Loading />}
        {phase === "disconnected" && <Button variant="primary" onClick={() => void enter()} disabled={!online}>Kết nối lại</Button>}
        {phase === "retry" && <Button variant="primary" icon={Send} onClick={() => void postAnswer()} disabled={!online}>Gửi lại câu trả lời</Button>}
        {phase === "conversation" && question && <Button variant="ghost" icon={SkipForward} onClick={() => void saveAnswer({ skipped: true })} disabled={!online}>Bỏ qua câu này</Button>}
        {phase === "conversation" && <Button variant="primary" icon={Send} onClick={() => void saveAnswer()} disabled={!online || !canSend}>Gửi câu trả lời</Button>}
        {(phase === "saving" || phase === "submitting") && <Button variant="primary" loading>{statusText}</Button>}
        {phase === "complete" && <Button variant="primary" icon={Send} onClick={() => void submitAll()} disabled={!online}>Kết thúc và nộp bài</Button>}
      </div>
    </div>
  );
}
