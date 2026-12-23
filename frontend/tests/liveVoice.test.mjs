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

function delegate(reply, { question = completionQuestion, offsetMs = 4300, initialAnswer = answer } = {}) {
  const candidate = new LiveTranscript();
  const interviewer = new LiveTranscript();
  if (initialAnswer) candidate.append({ event_id: "answer", delta: initialAnswer, start_ms: 550, end_ms: 2200 });
  interviewer.append({ event_id: "question-end", delta: question.slice(13), start_ms: 2700, end_ms: 3400 });
  interviewer.append({ event_id: "question-start", delta: question.slice(0, 13), start_ms: 2400, end_ms: 2700 });
  if (reply) candidate.append({ event_id: "reply", delta: ` ${reply}`, start_ms: 3600, end_ms: 4100 });
  return candidate.turnForDelegation(interviewer, offsetMs);
}

test("contextual confirmations accept natural replies and remove common short confirmations", () => {
  for (const reply of ["Rồi", "Dạ rồi.", "tiếp tục", "tiep tuc", "Tôi đã xong", "toi da xong"]) {
    assert.deepEqual(delegate(reply), { action: "submit", transcript: answer }, reply);
  }
  const natural = "Vậy là hết ý của mình, bạn chuyển chủ đề giúp nhé.";
  assert.deepEqual(delegate(natural), { action: "submit", transcript: answer });
});

test("silence, requests for time and continued answers do not finish the turn", () => {
  for (const reply of ["", "Chưa", "Dạ chưa, cho tôi thêm thời gian.", "Cho tôi nói tiếp.", "Để tôi bổ sung.",
    "Không.", "Còn một ý nữa là tôi dùng p95.", "Rồi, em muốn bổ sung một ý."]) {
    assert.equal(delegate(reply), null, reply);
  }
  assert.equal(delegate("Chưa", { initialAnswer: "Em không biết." }), null);
});

test("short acknowledgements require the completion question and fresh speech", () => {
  assert.equal(delegate("Rồi", { question: "Bạn đã dùng Redis bao giờ chưa?" }), null);
  assert.deepEqual(delegate("Em trả lời xong rồi ạ.", { question: "Bạn đã dùng Redis bao giờ chưa?" }),
    { action: "submit", transcript: answer });
  assert.equal(delegate("Nếu em trả lời xong thì sao", { question: "Bạn đã dùng Redis bao giờ chưa?" }), null);
  assert.equal(delegate(""), null);
  assert.equal(delegate("Rồi", { offsetMs: 3500 }), null);
  assert.equal(delegate("Rồi", { offsetMs: 10000 }), null);
});

test("edited text cannot substitute for an audible confirmation", () => {
  const candidate = new LiveTranscript();
  const draft = new LiveTranscript();
  draft.edit(`${answer} Tôi đã xong.`);
  assert.equal(candidate.turnForDelegation(new LiveTranscript(), 4500, draft), null);
});

function speech(transcript, delta, start_ms, end_ms) {
  transcript.append({ event_id: String(start_ms), delta, start_ms, end_ms });
}

test("an explicit spoken skip works without a confirmation or an answer", () => {
  const question = "Bạn đã dùng Redis bao giờ chưa?";
  for (const command of ["Cho em qua câu này.", "Dạ em không biết ạ.", "Xin bỏ qua câu hỏi này.", "Please skip this question."]) {
    assert.deepEqual(delegate(command, { question, initialAnswer: "" }), { action: "skip" }, command);
  }
  assert.deepEqual(delegate("Cho em qua câu này.", { question }), { action: "skip" });
  assert.equal(delegate("Em không biết.", { question }), null);
  assert.equal(delegate("Em không biết chi tiết, nhưng em sẽ thử đo lưu lượng trước.", { question }), null);
});

test("a candidate who continues speaking cancels an earlier delegation", () => {
  const candidate = new LiveTranscript();
  speech(candidate, answer, 500, 2200);
  speech(candidate, " Em trả lời xong rồi.", 3000, 4000);
  speech(candidate, " Khoan, em muốn bổ sung một điểm.", 4400, 5000);
  assert.equal(candidate.turnForDelegation(new LiveTranscript(), 4300), null);
});

test("audible completion submits the edited draft without using it to authorize the action", () => {
  const candidate = new LiveTranscript();
  const draft = new LiveTranscript();
  speech(candidate, answer, 500, 2200);
  draft.edit("Tôi dùng Redis để đo p95.");
  speech(candidate, "Em trả lời xong rồi.", 3000, 4000);
  speech(draft, "Em trả lời xong rồi.", 3000, 4000);
  assert.deepEqual(candidate.turnForDelegation(new LiveTranscript(), 4300, draft),
    { action: "submit", transcript: "Tôi dùng Redis để đo p95." });
});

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
