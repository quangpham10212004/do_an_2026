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

const completion = /(?:^|\s)(?:tôi|mình|em|cháu)\s+(?:đã\s+)?trả lời xong(?:\s+rồi)?[.!?…\s]*$/iu;

export function confirmedAnswer(transcript: string): string | null {
  const match = completion.exec(transcript);
  return match ? transcript.slice(0, match.index).trim() : null;
}

export class LiveTranscript {
  private fragments = new Map<string, TranscriptDelta>();
  private received = new Set<string>();
  private prefix = "";

  get text() {
    const deltas = [...this.fragments.values()].sort((a, b) => a.start_ms - b.start_ms);
    return (this.prefix + deltas.map((item) => item.delta).join("")).trimStart().slice(0, 8000);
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

  return {
    negotiate,
    play,
    mute(muted: boolean) { audio.muted = muted; },
    send(type: "session.instructions.append" | "session.thinking.append", content: string, delegationId: string | null) {
      if (closing || !started || channel.readyState !== "open") return null;
      const eventId = crypto.randomUUID();
      try {
        channel.send(JSON.stringify({ type, content, event_id: eventId, delegation_id: delegationId }));
        return eventId;
      } catch {
        return null;
      }
    },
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
