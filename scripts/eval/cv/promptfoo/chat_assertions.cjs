const { fold } = require('./assertions.cjs');

const TOPICS = {
  TARGET_ROLE: /vai tro|vi tri|ung tuyen|tro thanh|huong (di|nghe)|muc tieu|backend hay|theo huong/,
  FOCUS_AREAS: /tap trung|dao sau|uu tien|ky nang|chu de|mang nao|phan nao|hoc (them|truoc|gi)|chuyen sau/,
  PROJECT_EXPERIENCE: /du an|bai tap|san pham|thuc hanh|da lam|ap dung/,
  CURRENT_GAPS: /kho khan|tro ngai|thach thuc|vuong|chua tu tin|gap kho|kho nhat|can cai thien|ra sao|o dau/,
  TIMELINE: /bao lau|thoi gian|thoi han|khi nao|moc nao|thang nao|deadline|bao gio/,
  MENTORING_PREFERENCE: /hinh thuc|cach (nao|ho tro)|ho tro|huong dan|mentor giup|review|gop y|tan suat/,
};

function result(pass, reason) {
  return { pass, score: Number(pass), reason };
}

function completed(output) {
  return result(output.fallback === false, output.fallback ? 'The service used its fallback.' : 'OpenAI output accepted.');
}

function format(output, { vars }) {
  if (vars.task === 'enrichment_question') {
    const question = output.question;
    const pass = /[ăâêôơưđàáảãạềệểỉịòóỏõọùúủũụỳýỷỹỵ]/iu.test(question) &&
      /^[^?]+\?$/.test(question) && question.length <= 250;
    return result(pass, 'Expected one concise Vietnamese question, at most 250 characters.');
  }
  const prose = fold(output.goal);
  const sentences = output.goal.split(/[.!?]+(?:\s+|$)/).filter((sentence) => sentence.trim());
  const pass = sentences.length >= 3 && sentences.length <= 5 && output.goal.length <= 1200 &&
    /[ăâêôơưđàáảãạềệểỉịòóỏõọùúủũụỳýỷỹỵ]/iu.test(output.goal) &&
    !/\b(ban|toi|minh|chung toi|chung ta) (muon|can|da|dang|nen|co|se|gap)\b/.test(prose);
  return result(pass, `Expected 3–5 Vietnamese sentences in third person; found ${sentences.length} sentences.`);
}

function grounded(output, { vars }) {
  const expectations = JSON.parse(vars.expectations);
  if (vars.task === 'enrichment_question') {
    const { slot, question } = output;
    const allowed = Object.hasOwn(expectations, slot);
    const topic = allowed && (expectations[slot] ? new RegExp(expectations[slot]) : TOPICS[slot]);
    const pass = Boolean(topic?.test?.(fold(question)));
    return result(pass, `Expected a question about ${Object.keys(expectations).join(' or ')}; got ${slot}${allowed && !pass ? ' with mismatched wording' : ''}.`);
  }

  const missing = expectations.filter((pattern) => !new RegExp(pattern).test(fold(output.goal)));
  return result(missing.length === 0, missing.length ? `Missing goal evidence: ${missing.join(', ')}.` : 'Required goal evidence present.');
}

module.exports = { completed, format, grounded };
