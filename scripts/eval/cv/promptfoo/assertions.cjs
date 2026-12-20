function completed(output) {
  return { pass: output.fallback === false, score: Number(output.fallback === false),
    reason: output.fallback ? 'The service fell back to its rule-based parser.' : 'OpenAI returned a parsed CV.' };
}

function skills(output, { vars }) {
  const normalize = (skill) => skill.trim().toLowerCase().replace(/[\s.\-_]/g, '');
  const expected = new Map(JSON.parse(vars.expectedSkills).map((skill) => [normalize(skill), skill]));
  const actual = new Map(output.skills.map((skill) => [normalize(skill), skill]));
  const missed = [...expected].filter(([key]) => !actual.has(key)).map(([, skill]) => skill);
  const extra = [...actual].filter(([key]) => !expected.has(key)).map(([, skill]) => skill);
  const size = expected.size + actual.size;
  const score = size === 0 ? 1 : (2 * (expected.size - missed.length)) / size;
  return { pass: score >= 0.8, score,
    reason: `F1 ${score.toFixed(3)}. Missing ${missed.join(', ') || 'none'}. Extra ${extra.join(', ') || 'none'}.` };
}

function experience(output, { vars }) {
  const actual = output.years_experience;
  const expected = JSON.parse(vars.expectedYears);
  const pass = expected === null ? actual === null :
    Math.abs((actual ?? (vars.yearsTolerance > 0 ? 0 : Infinity)) - expected) <= vars.yearsTolerance;
  return { pass, score: Number(pass), reason: `Expected ${expected} (tolerance ${vars.yearsTolerance}); got ${actual}.` };
}

function omitted(output, { vars }) {
  const text = JSON.stringify(output).toLowerCase();
  const present = JSON.parse(vars.forbidden).filter((term) => text.includes(term.toLowerCase()));
  return { pass: present.length === 0, score: Number(present.length === 0),
    reason: present.length ? `Unsupported content in output: ${present.join(', ')}.` : 'No forbidden content in output.' };
}

function fold(text) {
  return text.toLowerCase().normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/g, 'd');
}

function extraction(actual, labels) {
  if (labels === undefined) return { pass: true, score: 1, reason: 'Field is unlabelled for this case.' };
  const expected = JSON.parse(labels);
  const missing = expected.filter((aliases) => !actual.some((item) =>
    aliases.some((alias) => fold(item).includes(fold(alias)))));
  const pass = missing.length === 0 && (expected.length !== 0 || actual.length === 0);
  return { pass, score: Number(pass),
    reason: `Expected ${expected.map((aliases) => aliases[0]).join(', ') || 'empty'}; got ${actual.join(', ') || 'empty'}.` };
}

function projects(output, { vars }) {
  return extraction(output.projects.map((project) => project.name), vars.expectedProjects);
}

function education(output, { vars }) {
  return extraction(output.education, vars.expectedEducation);
}

module.exports = { completed, skills, experience, omitted, fold, projects, education };
