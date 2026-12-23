import type { VerifyResponsePause } from "@/types/verification";

type TranscriptDelta = {
  event_id: string;
  delta: string;
  start_ms: number;
  end_ms: number;
};

export type LiveVoiceEvent =
  | { type: "session.started" | "session.closed" }
  | ({ type: "session.input_transcript.delta" | "session.output_transcript.delta" } & TranscriptDelta)
  | { type: "session.delegation.created"; offset_ms: number; delegation: { id: string; target: string } }
  | { type: "error" };

const explicitCompletion = /(^|[\s,.;:!?…])(?:t[oô]i|m[ìi]nh|em|ch[áa]u|ch[úu]ng t[oô]i)\s+(?:(?:đã|da)\s+)?(?:tr[ảa] l[ờo]i\s+)?xong(?:\s+r[ồo]i)?(?:\s+[ạa])?[.!?…\s]*$/iu;
const completionQuestion = /\bban (?:da )?tra loi xong(?: cau nay)? chua[.!?…\s]*$/u;
const contextualCompletion = /^(?:da|vang|roi|xong(?: roi)?|tiep tuc|(?:qua|sang) cau tiep theo|(?:vay la )?het y cua (?:toi|minh|em)(?: ban chuyen chu de giup nhe)?)$/u;
const spokenSkip = /^(?:(?:cho (?:toi|minh|em|chau) (?:qua|bo qua)|(?:(?:toi|minh|em|chau) )?(?:(?:xin|muon) )?bo qua)(?: cau(?: hoi)? nay)?|(?:please )?skip(?: this(?: question)?)?)$/u;
const noAnswer = /^(?:(?:toi|minh|em|chau) )?(?:(?:khong|chua) biet(?: (?:cach )?tra loi)?|(?:khong the|chua the) tra loi|khong tra loi duoc|chiu)(?: cau(?: hoi)? nay)?$|^i (?:(?:don t|do not) know(?: the answer)?|(?:can t|cannot) answer(?: this(?: question)?)?)$/u;
const responsePauseMs = 30_000;

type SpokenTurn = { action: "skip" } | { action: "submit"; transcript: string };

function foldVietnamese(text: string) {
  return text.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d").trim();
}

function spokenWords(text: string) {
  return foldVietnamese(text).replace(/[^\p{L}\p{N}]+/gu, " ").trim().replace(/^(?:da|vang) (?=\S)/u, "").replace(/ a$/u, "");
}

export function confirmedAnswer(transcript: string): string | null {
  const text = transcript.normalize("NFC");
  const match = explicitCompletion.exec(text);
  return match ? text.slice(0, match.index + match[1].length).trim() : null;
}

export class LiveTranscript {
  private fragments = new Map<string, TranscriptDelta>();
  private received = new Set<string>();
  private prefix = "";

  get text() {
    return this.join(this.ordered()).trimStart().slice(0, 8000);
  }

  private ordered() {
    return [...this.fragments.values()].sort((a, b) => a.start_ms - b.start_ms);
  }

  private join(deltas: TranscriptDelta[]) {
    return this.prefix + deltas.map((item) => item.delta).join("");
  }

  responsePauses(assistant: LiveTranscript): VerifyResponsePause[] {
    const timeline = [
      ...assistant.ordered().map((part) => ({ ...part, candidate: false })),
      ...this.ordered().map((part) => ({ ...part, candidate: true })),
    ].sort((a, b) => a.start_ms - b.start_ms);
    const pauses: VerifyResponsePause[] = [];
    let prompt = "";
    let promptEnd = 0;
    let candidateEnd = -1;
    let overlapsSpeech = false;
    for (const part of timeline) {
      if (!Number.isFinite(part.start_ms) || !Number.isFinite(part.end_ms) || part.start_ms < 0
        || part.end_ms < part.start_ms || !part.delta.trim()) continue;
      if (!part.candidate) {
        prompt += part.delta;
        promptEnd = Math.max(promptEnd, part.end_ms);
        overlapsSpeech ||= part.start_ms < candidateEnd;
        continue;
      }
      if (!/[\p{L}\p{N}]/u.test(part.delta)) continue;
      const question = prompt.trim();
      const durationMs = Math.round(part.start_ms - promptEnd);
      // The scripted opening can be phrased as an instruction. Subsequent turns must be questions.
      if (question && !overlapsSpeech && (candidateEnd === -1 || question.endsWith("?"))
        && !completionQuestion.test(foldVietnamese(question))
        && durationMs >= responsePauseMs && durationMs <= 1_800_000) {
        pauses.push({ question: [...question].slice(-600).join(""), durationMs });
        if (pauses.length === 8) break;
      }
      candidateEnd = Math.max(candidateEnd, part.end_ms);
      prompt = "";
      promptEnd = 0;
      overlapsSpeech = false;
    }
    return pauses;
  }

  /** Validate a delegation against speech from this question. Draft edits supply evidence only. */
  turnForDelegation(assistant: LiveTranscript, offsetMs: number, draft: LiveTranscript = this): SpokenTurn | null {
    const fragments = this.ordered();
    if (!Number.isFinite(offsetMs) || fragments.some((part) => part.start_ms > offsetMs && /\p{L}/u.test(part.delta))) return null;
    const spoken = fragments.filter((part) => part.start_ms <= offsetMs);
    const lastCandidate = spoken.at(-1);
    if (!lastCandidate || offsetMs - lastCandidate.end_ms > 5000) return null;
    const spokenText = spoken.map((part) => part.delta).join("").trim();
    const draftFragments = draft.ordered().filter((part) => part.start_ms <= offsetMs);
    const transcript = draft.join(draftFragments).trim();
    const assistantBeforeReply = assistant.ordered().filter((part) => part.end_ms <= lastCandidate.start_ms);
    const promptEnd = assistantBeforeReply.at(-1)?.end_ms;
    const answeringConfirmation = promptEnd !== undefined && completionQuestion.test(foldVietnamese(assistant.join(assistantBeforeReply)));
    // A gap between transcript fragments can mark a separate spoken request even without punctuation.
    let tailStart = spoken.length - 1;
    const boundary = answeringConfirmation ? promptEnd : 0;
    while (tailStart > 0 && spoken[tailStart - 1].start_ms >= boundary
      && spoken[tailStart].start_ms - spoken[tailStart - 1].end_ms < 750) tailStart -= 1;
    const tail = spoken.slice(tailStart).map((part) => part.delta).join("").trim().replace(/[.!?…]+$/u, "");
    const lastClause = tail.split(/[,.!?;…]+/u).at(-1) ?? "";
    const completionPrefix = confirmedAnswer(lastClause);
    const answered = completionPrefix !== null && /^(?:da|vang)?$/u.test(spokenWords(completionPrefix))
      ? confirmedAnswer(spokenText) ?? spoken.slice(0, tailStart).map((part) => part.delta).join("").trim()
      : null;
    const priorSpeech = answeringConfirmation ? spoken.filter((part) => part.start_ms < promptEnd) : spoken;
    const priorWords = spokenWords(priorSpeech.map((part) => part.delta).join(""));
    const reply = answeringConfirmation ? spoken.filter((part) => part.start_ms >= promptEnd).map((part) => part.delta).join("") : "";
    const confirmedContext = contextualCompletion.test(spokenWords(reply));
    if (spokenSkip.test(spokenWords(lastClause)) || ((!answeringConfirmation || confirmedContext) && noAnswer.test(priorWords))
      || (answered !== null && noAnswer.test(spokenWords(answered)))) {
      return { action: "skip" };
    }
    if (answered !== null) {
      const answer = confirmedAnswer(transcript)
        ?? draft.join(draftFragments.filter((part) => part.start_ms < spoken[tailStart].start_ms)).trim();
      return answer ? { action: "submit", transcript: answer.slice(0, 8000) } : null;
    }
    if (!answeringConfirmation) return null;
    const answer = draft.join(draftFragments.filter((part) => part.start_ms < promptEnd)).trim();
    return answer && confirmedContext
      ? { action: "submit", transcript: answer.slice(0, 8000) }
      : null;
  }

  append(delta: TranscriptDelta) {
    if (this.received.has(delta.event_id)) return;
    this.received.add(delta.event_id);
    this.fragments.set(delta.event_id, delta);
  }

  edit(text: string) {
    this.prefix = text;
    this.fragments.clear();
  }
}

export function openLiveVoice(
  mic: MediaStreamTrack,
  opening: string,
  exchange: (offer: string) => Promise<{ answerSdp: string }>,
  receive: (event: LiveVoiceEvent) => void,
  disconnected: () => void,
  audioBlocked: (blocked: boolean) => void,
) {
  const peer = new RTCPeerConnection();
  const audio = new Audio();
  audio.autoplay = true;
  peer.addTrack(mic, new MediaStream([mic]));
  const channel = peer.createDataChannel("oai-events");
  let started = false;
  let closing = false;
  let disconnectTimer: ReturnType<typeof setTimeout> | undefined;

  function play() {
    if (audio.srcObject) void audio.play().then(() => audioBlocked(false)).catch(() => audioBlocked(true));
  }

  function release() {
    clearTimeout(startupTimer);
    clearTimeout(disconnectTimer);
    mic.removeEventListener("ended", fail);
    channel.close();
    peer.close();
    audio.srcObject = null;
  }

  function fail() {
    if (closing) return;
    closing = true;
    release();
    disconnected();
  }

  const startupTimer = setTimeout(fail, 30_000);
  mic.addEventListener("ended", fail, { once: true });

  peer.ontrack = ({ track, streams }) => {
    if (closing || track.kind !== "audio") return;
    audio.srcObject = streams[0] ?? new MediaStream([track]);
    play();
  };
  peer.onconnectionstatechange = () => {
    clearTimeout(disconnectTimer);
    if (peer.connectionState === "failed") fail();
    if (peer.connectionState === "disconnected") disconnectTimer = setTimeout(fail, 5000);
  };
  channel.onclose = fail;
  channel.onerror = fail;
  channel.onmessage = ({ data }) => {
    if (typeof data !== "string") return;
    let event: LiveVoiceEvent;
    try { event = JSON.parse(data); } catch { return; }
    if (!event || typeof event.type !== "string") return;
    if (event.type === "session.closed") {
      if (closing) release(); else fail();
      return;
    }
    if (closing) return;
    if (event.type === "session.started") {
      if (started) return;
      started = true;
      clearTimeout(startupTimer);
      if (!send("session.instructions.append", spokenLine(opening), null)) {
        fail();
        return;
      }
    }
    receive(event);
  };

  async function negotiate() {
    try {
      await peer.setLocalDescription(await peer.createOffer());
      if (peer.iceGatheringState !== "complete") {
        await new Promise<void>((resolve) => {
          const done = () => {
            clearTimeout(timer);
            peer.removeEventListener("icegatheringstatechange", check);
            resolve();
          };
          const check = () => { if (peer.iceGatheringState === "complete") done(); };
          const timer = setTimeout(done, 4000);
          peer.addEventListener("icegatheringstatechange", check);
          check();
        });
      }
      if (closing) return;
      const offer = peer.localDescription?.sdp;
      if (!offer) throw new Error("Không tạo được kết nối WebRTC.");
      const { answerSdp } = await exchange(offer);
      if (!closing) await peer.setRemoteDescription({ type: "answer", sdp: answerSdp });
    } catch (error) {
      if (closing) return;
      closing = true;
      release();
      throw error;
    }
  }

  function send(type: "session.instructions.append" | "session.thinking.append", content: string, delegationId: string | null) {
    if (closing || !started || channel.readyState !== "open") return null;
    const eventId = crypto.randomUUID();
    try {
      channel.send(JSON.stringify({ type, content, event_id: eventId, delegation_id: delegationId }));
      return eventId;
    } catch {
      return null;
    }
  }

  return {
    negotiate,
    play,
    mute(muted: boolean) { audio.muted = muted; },
    send,
    close() {
      if (closing) return;
      closing = true;
      audio.pause();
      if (started && channel.readyState === "open") {
        try {
          channel.send(JSON.stringify({ type: "session.close" }));
          setTimeout(release, 1000);
          return;
        } catch { /* Kênh có thể vừa đóng. */ }
      }
      release();
    },
  };
}

export function spokenLine(line: string) {
  return `Đọc nguyên văn lời thoại sau bằng tiếng Việt ngay bây giờ, rồi lắng nghe: <say>${line}</say>`;
}

export function recordAnswer(stream: MediaStream) {
  if (typeof MediaRecorder === "undefined") return null;
  const formats = stream.getVideoTracks().length
    ? ["video/webm;codecs=vp9,opus", "video/webm;codecs=vp8,opus", "video/webm", "video/mp4"]
    : ["audio/webm;codecs=opus", "audio/webm", "audio/mp4"];
  const mimeType = formats.find((format) => MediaRecorder.isTypeSupported(format));
  try {
    const recorder = new MediaRecorder(stream, { mimeType, videoBitsPerSecond: 500_000, audioBitsPerSecond: 64_000 });
    const chunks: Blob[] = [];
    recorder.ondataavailable = ({ data }) => { if (data.size) chunks.push(data); };
    const blob = () => chunks.length ? new Blob(chunks, { type: recorder.mimeType }) : null;
    const finished = new Promise<Blob | null>((resolve) => {
      recorder.onstop = () => resolve(blob());
      recorder.onerror = () => resolve(blob());
    });
    recorder.start(1000);
    return {
      stop() {
        if (recorder.state !== "inactive") recorder.stop();
        return finished;
      },
      discard() {
        recorder.ondataavailable = null;
        if (recorder.state !== "inactive") recorder.stop();
      },
    };
  } catch {
    return null;
  }
}
