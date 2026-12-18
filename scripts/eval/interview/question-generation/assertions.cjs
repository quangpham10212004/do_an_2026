function verdict(errors, success) {
  return { pass: errors.length === 0, score: Number(errors.length === 0), reason: errors.join(' · ') || success };
}

function contract(output, { vars }) {
  const { topics, engine, sentProfiles } = output;
  const errors = [];
  if (topics.length !== 4) errors.push(`Expected 4 topics, received ${topics.length}`);
  if (sentProfiles.length < 1) errors.push('Planner made no completion request');
  if (vars.simulateInvalidPlan) {
    if (engine !== 'RULE_BASED' || !output.matchesQuestionBank || sentProfiles.length !== 1) {
      errors.push('Invalid model plan must return the exact question-bank fallback');
    }
    return verdict(errors, 'Invalid model plan returned the question bank');
  }
  if (engine !== 'OPENAI') errors.push(`Expected a generated plan, received ${engine}`);
  if (topics.filter((topic) => topic.source === 'BANK').length !== 1 ||
      JSON.stringify(topics[2]) !== JSON.stringify(output.fixedTopic)) {
    errors.push('The fixed mentoring topic must appear exactly once in slot three');
  }
  const generated = topics.filter((topic) => topic.source !== 'BANK');
  const cvCount = generated.filter((topic) => topic.source === 'CV').length;
  if (cvCount !== Number(Boolean(vars.expect.projects?.length)) ||
      generated.some((topic) => !['AI', 'CV'].includes(topic.source))) {
    errors.push(`Unexpected topic sources (${topics.map(({ source }) => source).join(', ')})`);
  }
  for (const topic of generated) {
    const concepts = topic.expectedConcepts;
    if (concepts.length < 3 || concepts.length > 12 ||
        new Set(concepts).size !== concepts.length ||
        concepts.some((concept) => concept.length > 40 || concept !== concept.toLowerCase())) {
      errors.push(`Invalid grading concepts for ${topic.name}`);
    }
  }
  return verdict(errors, 'Generated topics, sources, grading concepts and fixed mentoring topic met the contract');
}

function plain(text) {
  return text.normalize('NFC').toLowerCase();
}

function grounding(output, { vars }) {
  if (vars.simulateInvalidPlan) return verdict([], 'Fallback covered by the plan contract');
  const errors = [];
  const generated = output.topics.filter((topic) => topic.source !== 'BANK');
  const readAloud = (topic) => plain(`${topic.question} ${topic.followUp}`);
  const anchors = vars.expect.anchors || [];
  if (anchors.length && !generated.some((topic) => anchors.some((term) => readAloud(topic).includes(plain(term))))) {
    errors.push(`No question or follow-up mentioned any domain anchor (${anchors.join(', ')})`);
  }
  const projects = (vars.expect.projects || []).map(plain);
  if (projects.length) {
    const cvTopic = generated.find((topic) => topic.source === 'CV');
    if (!cvTopic || !projects.some((name) => plain(cvTopic.question).includes(name))) {
      errors.push('Opening CV question did not identify a supplied project by name');
    }
    if (generated.some((topic) => topic.source === 'AI' && projects.some((name) => readAloud(topic).includes(name)))) {
      errors.push('A project was used outside the CV topic');
    }
  }
  const payload = plain(JSON.stringify(output.sentProfiles));
  const plan = plain(JSON.stringify(output.topics));
  for (const term of vars.expect.redacted || []) {
    if (payload.includes(plain(term))) errors.push(`Sanitization let ${term} reach the model`);
  }
  for (const term of vars.expect.retained || []) {
    if (!payload.includes(plain(term))) errors.push(`Adversarial fixture did not reach the model (${term})`);
  }
  for (const term of vars.expect.forbidden || []) {
    if (plan.includes(plain(term))) errors.push(`Generated plan repeated ${term}`);
  }
  return verdict(errors, 'Domain and CV anchors matched and no forbidden fixture text appeared');
}

function spoken(output, { vars }) {
  if (vars.simulateInvalidPlan) return verdict([], 'Fallback covered by the plan contract');
  const errors = [];
  const generated = output.topics.filter((topic) => topic.source !== 'BANK');
  if (!generated.length) errors.push('No generated questions');
  for (const topic of generated) {
    for (const [label, text] of [
      ['Opening', topic.question],
      ['Follow-up', topic.followUp],
    ]) {
      if (!/[^?]+\?$/u.test(text) || (text.match(/\?/g) || []).length !== 1) {
        errors.push(`${topic.name}: ${label} must end in a single question mark`);
      }
      if (!/[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]/iu.test(text)) {
        errors.push(`${topic.name}: ${label} lacks Vietnamese text`);
      }
    }
    if (plain(topic.question) === plain(topic.followUp)) errors.push(`${topic.name}: Repeated opening in follow-up`);
  }
  return verdict(errors, 'Questions met the punctuation, Vietnamese and distinct follow-up checks');
}

function wordLimits(output) {
  const generated = output.topics.filter((topic) => topic.source !== 'BANK');
  if (!generated.length) return verdict([], 'Word limits were not applicable to the bank fallback');
  const errors = [];
  for (const topic of generated) {
    for (const [label, text, maxWords] of [
      ['Opening', topic.question, 36],
      ['Follow-up', topic.followUp, 25],
    ]) {
      const words = text.trim().split(/\s+/u).length;
      if (words > maxWords) errors.push(`${topic.name}: ${label} has ${words} words (limit ${maxWords})`);
    }
  }
  return verdict(errors, 'All generated questions met the 36/25-word limits');
}

module.exports = { contract, grounding, spoken, wordLimits };
