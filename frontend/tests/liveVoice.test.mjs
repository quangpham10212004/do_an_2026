import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import ts from "typescript";

const source = readFileSync(new URL("../src/features/verification/liveVoice.ts", import.meta.url), "utf8");
const { outputText } = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ES2022, target: ts.ScriptTarget.ES2022 },
});
const { LiveTranscript } = await import(`data:text/javascript;base64,${Buffer.from(outputText).toString("base64")}`);

const answer = "Tôi dùng Redis để đo độ trễ.";
const completionQuestion = "Bạn đã trả lời xong câu này chưa?";

function delegate(reply, { question = completionQuestion, offsetMs = 4300 } = {}) {
  const candidate = new LiveTranscript();
  const interviewer = new LiveTranscript();
  candidate.append({ event_id: "answer", delta: answer, start_ms: 550, end_ms: 2200 });
  interviewer.append({ event_id: "question-end", delta: question.slice(13), start_ms: 2700, end_ms: 3400 });
  interviewer.append({ event_id: "question-start", delta: question.slice(0, 13), start_ms: 2400, end_ms: 2700 });
  if (reply) candidate.append({ event_id: "reply", delta: ` ${reply}`, start_ms: 3600, end_ms: 4100 });
  return candidate.answerForDelegation(interviewer, offsetMs);
}

test("contextual confirmations accept natural replies and remove common short confirmations", () => {
  for (const reply of ["Rồi", "Dạ rồi.", "tiếp tục", "tiep tuc", "Tôi đã xong", "toi da xong"]) {
    assert.equal(delegate(reply), answer, reply);
  }
  const natural = "Vậy là hết ý của mình, bạn chuyển chủ đề giúp nhé.";
  assert.equal(delegate(natural), `${answer} ${natural}`);
});

test("clear refusals and requests for more time never finish the answer", () => {
  for (const reply of ["Chưa", "Dạ chưa, cho tôi thêm thời gian.", "Cho tôi nói tiếp.", "Để tôi bổ sung.", "Không."]) {
    assert.equal(delegate(reply), null, reply);
  }
});

test("short acknowledgements require the completion question and fresh speech", () => {
  assert.equal(delegate("Rồi", { question: "Bạn đã dùng Redis bao giờ chưa?" }), null);
  assert.equal(delegate("Tôi đã xong", { question: "Bạn đã dùng Redis bao giờ chưa?" }), answer);
  assert.equal(delegate(""), null);
  assert.equal(delegate("Rồi", { offsetMs: 3500 }), null);
  assert.equal(delegate("Rồi", { offsetMs: 10000 }), null);
});

test("edited text cannot substitute for an audible confirmation", () => {
  const candidate = new LiveTranscript();
  candidate.edit(`${answer} Tôi đã xong.`);
  assert.equal(candidate.answerForDelegation(new LiveTranscript(), 4500), null);
});

function speech(transcript, delta, start_ms, end_ms) {
  transcript.append({ event_id: String(start_ms), delta, start_ms, end_ms });
}

test("pause timing uses the actual end of the prompt and beginning of the spoken reply", () => {
  const candidate = new LiveTranscript();
  const interviewer = new LiveTranscript();
  speech(interviewer, " quyết định.", 1500, 3000);
  speech(interviewer, "Hãy giải thích", 1000, 1500);
  speech(candidate, answer, 33000, 35000);
  const followUp = "Bạn đã đo độ trễ bằng cách nào?";
  speech(interviewer, followUp, 36000, 39000);
  speech(candidate, "Tôi đo p95.", 74000, 75000);
  assert.deepEqual(candidate.responsePauses(interviewer), [
    { question: "Hãy giải thích quyết định.", durationMs: 30000 },
    { question: followUp, durationMs: 35000 },
  ]);
});

test("short waits, overlapping speech, pauses within an answer, and completion replies are omitted", () => {
  const candidate = new LiveTranscript();
  const interviewer = new LiveTranscript();
  speech(interviewer, "Bạn đã dùng gì?", 1000, 3000);
  speech(candidate, answer, 32999, 35000);
  speech(candidate, "Tôi cũng đo p95.", 70000, 73000);
  speech(interviewer, "Bạn đo ở đâu?", 71000, 74000);
  speech(candidate, "Ở API.", 108000, 109000);
  speech(interviewer, completionQuestion, 110000, 112000);
  speech(candidate, "Rồi.", 150000, 151000);
  speech(interviewer, "Còn ở cơ sở dữ liệu thì sao?", 152000, 154000);
  assert.deepEqual(candidate.responsePauses(interviewer), []);
});
