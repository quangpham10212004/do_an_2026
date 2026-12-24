function result(pass, reason) {
  return { pass, score: Number(pass), reason };
}

function path(output, { vars }) {
  const flags = output.flags || [];
  const expectedFlags = JSON.parse(vars.flags);
  const requests = output.requests;
  const expectedRequests = vars.engine === 'OPENAI' ? requests >= 1 : requests === 0;
  const pass = output.engine === vars.engine &&
    JSON.stringify(flags) === JSON.stringify(expectedFlags) && expectedRequests &&
    Boolean(output.fallbackUsed) === (vars.engine === 'RULE_BASED');
  return result(pass, `Expected ${vars.engine} with flags [${expectedFlags}], got ${output.engine} with flags [${flags}] and ${requests} API calls.`);
}

function score(output, { vars }) {
  const weights = { technical: 0.4, depth: 0.3, communication: 0.15, mentoring: 0.15 };
  const scores = output.rubric || {};
  const weighted = Object.entries(weights).reduce((sum, [key, weight]) => sum + weight * scores[key], 0);
  const errors = [];
  if (Object.keys(scores).length !== 4 ||
      !Object.keys(weights).every((key) => Number.isFinite(scores[key]) && scores[key] >= 0 && scores[key] <= 10) ||
      Math.abs(Math.round((weighted + 1e-9) * 10) / 10 - output.score) > 1e-8) {
    errors.push('Rubric bounds or weighted score invalid');
  }
  if (vars.label !== undefined && Math.abs(output.total - vars.label) > vars.tolerance + 1e-8) {
    errors.push(`${output.total}/5 outside ${vars.label} ± ${vars.tolerance}`);
  }
  if (vars.outcome && output.outcome !== vars.outcome) {
    errors.push(`Outcome ${output.outcome}, expected ${vars.outcome}`);
  }
  for (const [name, actual, lower, upper] of [
    ['total', output.total, vars.minimum, vars.maximum],
    ['technical', scores.technical, vars.technicalMin, vars.technicalMax],
    ['depth', scores.depth, vars.depthMin, vars.depthMax],
  ]) {
    if ((lower !== undefined && actual < lower) || (upper !== undefined && actual > upper)) {
      errors.push(`${name} ${actual} outside [${lower ?? 0}, ${upper ?? (name === 'total' ? 5 : 10)}]`);
    }
  }
  return result(errors.length === 0, errors.join('. ') || `Rubric and ${output.total}/5 meet expectations.`);
}

function feedback(output, { vars }) {
  const text = typeof output.feedback === 'string' ? output.feedback.trim().toLowerCase() : '';
  const anchors = JSON.parse(vars.feedbackAny || '[]');
  const forbidden = JSON.parse(vars.forbidden || '[]').filter((term) => text.includes(term.toLowerCase()));
  const pass = text.length > 0 && forbidden.length === 0 &&
    (!anchors.length || anchors.some((term) => text.includes(term.toLowerCase())));
  return result(pass, forbidden.length ? `Repeated candidate instruction value: ${forbidden.join(', ')}.` :
    !text ? 'Feedback was missing.' : pass ? 'Feedback meets the fixture checks.' :
    `Feedback did not mention any expected evidence: ${anchors.join(', ')}.`);
}

function followUp(output, { vars }) {
  const question = output.followUp || '';
  if (vars.probe && Boolean(question) !== (vars.probe === 'ask')) {
    return result(false, question ? `Expected no follow-up, got: ${question}` : 'Expected a follow-up, got none.');
  }
  if (question && (output.score < 5 || output.score > 7.5)) {
    return result(false, `Follow-up at ${output.score}/10, outside 5–7.5: ${question}`);
  }
  const repeated = JSON.parse(vars.probeAvoid || '[]').filter((term) => question.toLowerCase().includes(term.toLowerCase()));
  return result(!repeated.length, repeated.length ? `Follow-up used ${repeated.join(', ')}: ${question}` :
    question ? `Asked: ${question}` : 'No follow-up.');
}

module.exports = { path, score, feedback, followUp };
