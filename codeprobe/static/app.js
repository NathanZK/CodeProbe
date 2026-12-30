'use strict';

// --- helpers ---------------------------------------------------------------------------------

/** Build a DOM element. Children are inserted as text, so exercise content can never become markup. */
function h(tag, props = {}, ...children) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (value !== undefined && value !== false && value !== null) el.setAttribute(key === 'cls' ? 'class' : key, value === true ? '' : value);
  }
  el.append(...children.flat(Infinity).filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}

/** Markdown comes from an agent, so it is sanitised. */
function markdown(text) {
  const el = h('div');
  el.innerHTML = DOMPurify.sanitize(marked.parse(text), { FORBID_TAGS: ['style', 'form', 'img'] });
  return el;
}

async function api(path, body) {
  let response;
  try {
    response = await fetch('/api' + path, body === undefined ? {} : {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    });
  } catch {
    throw new Error('CodeProbe is not answering. Is it still running?');
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

const view = document.getElementById('view');
const actions = document.getElementById('actions');
const when = (seconds) => new Date(seconds * 1000).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' });
const clock = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
const words = (text) => text.replaceAll('_', ' ');

const STATUS = {
  accepted: ['Accepted', 'good'], pass: ['Passed', 'good'], wrong_answer: ['Wrong answer', 'bad'], error: ['Runtime error', 'bad'],
  load_error: ['Code does not load', 'bad'], timeout: ['Time limit exceeded', 'bad'], memory_limit: ['Memory limit exceeded', 'bad'],
  output_limit: ['Output limit exceeded', 'bad'], deadlock: ['Deadlock', 'bad'], crashed: ['Process ended early', 'bad'],
  interrupted: ['Interrupted', 'muted'], running: ['Running', 'muted'], invalid_case: ['Invalid test case', 'warn'],
};
const SOLVED = { new: ['', 'muted', 'Not tried'], attempted: ['◐', 'warn', 'Attempted'], solved_with_help: ['✓', 'warn', 'Solved with help'], solved: ['✓', 'good', 'Solved'] };
const EVIDENCE = {
  struggling: ['not passed yet', 'bad'], due_for_review: ['time to review', 'warn'], assisted: ['solved with help', 'warn'],
  never_practised: ['not tried', 'muted'], independent: ['solved alone', 'good'],
};
const LEVELS = ['easy', 'medium', 'hard'];
const byLevel = (a, b) => LEVELS.indexOf(a.difficulty) - LEVELS.indexOf(b.difficulty) || a.title.localeCompare(b.title);
const count = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

/** "Title II" for a harder version of Title. Without its original it has no number. */
const familyTag = (e) => e.harder ? [' ', h('span', { cls: 'tag' }, e.numbered || 'harder version')] : null;

/** A link out of the app, only to https. */
const external = (url, text) => (/^https:\/\//.test(url || '') ? h('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, text) : null);

const topicLinks = (topics) => topics.map((t, i) => [i ? ', ' : '', h('a', { href: `#/topic/${t.id}` }, t.name)]);

const copyButton = (text) => h('button', { onclick: (e) => navigator.clipboard.writeText(text).then(() => { e.target.textContent = 'Copied'; }) }, 'Copy prompt');

/** Status mark, title and level of one exercise. */
function exerciseLink(e) {
  const [mark, tone, status] = SOLVED[e.status];
  return [h('span', { cls: tone, role: 'img', title: status, 'aria-label': status }, mark || '○'), ' ', h('a', { href: `#/e/${e.id}` }, e.title), ' ',
    h('span', { cls: e.difficulty }, e.difficulty), e.task === 'fix' ? [' ', h('span', { cls: 'tag' }, 'debugging')] : null, familyTag(e)];
}

function nextCard(next, title) {
  const e = next.exercise;
  return [h('h1', {}, title), h('p', {}, exerciseLink(e)), h('p', { cls: 'muted' }, next.why),
    h('button', { cls: 'primary', onclick: () => { location.hash = `#/e/${e.id}`; } }, next.status === 'never_practised' ? 'Start' : 'Open')];
}

function verdict(status, cls = '') {
  const [label, colour] = STATUS[status] || [status, 'bad'];
  return h('span', { cls: `${colour} ${cls}` }, label);
}

// --- showing test cases as Python ------------------------------------------------------------

function py(v) {
  if (v === null || v === undefined) return 'None';
  if (v === true) return 'True';
  if (v === false) return 'False';
  if (Array.isArray(v)) return `[${v.map(py).join(', ')}]`;
  if (typeof v === 'object') {
    if ('$ref' in v) return v.$ref;
    if ('$new' in v) return (v.$as ? `${v.$as} := ` : '') + `${v.$new}(${(v.args || []).map(py).join(', ')})`;
    return `{${Object.entries(v).map(([k, x]) => `${JSON.stringify(k)}: ${py(x)}`).join(', ')}}`;
  }
  return JSON.stringify(v);
}

const raises = (v) => v && typeof v === 'object' && Object.keys(v).join() === 'raises';
const outcome = (v) => (raises(v) ? `raises ${v.raises}` : py(v));
const callText = (s) => `${s.on ? s.on + '.' : ''}${s.call}(${(s.args || []).map(py).join(', ')})`;
const short = (text) => (text.length > 2000 ? `${text.slice(0, 2000)}…` : text);
const raceOutcome = (o) => Object.entries(o).map(([k, v]) => `${k} ${raises(v) ? outcome(v) : '→ ' + py(v)}`).join(', ');

function expected(step) {
  if (step.race) return step.expect_any.map(raceOutcome).join('\n     or ');
  if ('expect_any' in step) return step.expect_any.map(outcome).join(' or ');
  if ('raises' in step) return `raises ${step.raises}`;
  return 'expect' in step ? py(step.expect) : null;
}

function stepLines(step, row) {
  const lines = [];
  if ('advance' in step) return [h('div', { cls: 'muted' }, `advance ${step.advance}`)];
  if (step.race) {
    lines.push(h('div', { cls: 'muted' }, '# at the same time, in every interleaving'));
    for (const [name, call] of Object.entries(step.race)) lines.push(h('div', {}, `${name}: ${callText(call)}`));
  } else lines.push(h('div', {}, short(callText(step))));
  const want = expected(step);
  if (!row) {
    if (want !== null) lines.push(h('div', { cls: 'muted' }, `  => ${want}`));
    return lines;
  }
  const got = 'got' in row ? (step.race ? raceOutcome(row.got) : outcome(row.got)) : 'no answer';
  lines.push(h('div', { cls: row.ok ? '' : 'bad' }, `  output:   ${short(got)}`));
  if (want !== null) lines.push(h('div', { cls: 'muted' }, `  expected: ${short(want)}`));
  else if ('reference' in row) lines.push(h('div', { cls: 'muted' }, `  expected: ${short(outcome(row.reference))} (not checked)`));
  return lines;
}

function caseSteps(ex, c) {
  return c.steps || [{ call: ex.entry.name, ...Object.fromEntries(['args', 'expect', 'raises', 'expect_any'].filter((k) => k in c).map((k) => [k, c[k]])) }];
}

const constructor = (ex, init) => (ex.entry.kind === 'class' ? `${ex.entry.name}(${(init || []).map(py).join(', ')})` : null);

function caseBody(ex, c, rows) {
  const init = rows && c.init === undefined ? null : constructor(ex, c.init); // old submissions did not record it
  const steps = rows && rows.length ? rows.map((r) => stepLines(r.step, r)) : caseSteps(ex, c).map((s) => stepLines(s));
  return h('div', { cls: 'steps' }, init ? h('div', {}, short(init)) : null, steps);
}

function resultCase(ex, r, open, onUse) {
  const detail = [];
  if (onUse && r.status !== 'pass' && !r.custom && (r.steps || ex.examples.some((c) => c.name === r.name))) {
    detail.push(h('button', { onclick: () => onUse(r) }, 'Add to test cases'));
  }
  if (r.feedback) detail.push(h('p', {}, h('strong', {}, r.feedback)));
  const example = !r.hidden && !r.custom && r.status !== 'pass' && ex.examples.find((c) => c.name === r.name);
  if (example && example.explanation) detail.push(h('p', {}, markdownInline(example.explanation)));
  if (r.rules && r.rules.length) detail.push(h('p', { cls: 'muted' }, r.rules.length > 1 ? 'Rules this case checks:' : 'The rule:'), h('ul', { cls: 'rules' }, r.rules.map((t) => h('li', {}, markdownInline(t)))));
  if (r.rows && (r.rows.length || r.steps)) detail.push(caseBody(ex, r, r.rows));
  if (r.custom && r.status !== 'pass' && r.status !== 'invalid_case') detail.push(h('p', { cls: 'muted' }, 'This is your own case: check that its inputs respect the constraints.'));
  if (r.error) {
    const where = r.error.line ? ` (solution.py, line ${r.error.line})` : '';
    detail.push(h('p', { cls: 'error-text mono' }, `${r.error.types[0] || 'Exception'}${r.error.message ? ': ' + r.error.message : ''}${where}`));
  }
  if (r.interleavings) {
    const { explored, exhaustive } = r.interleavings;
    detail.push(h('p', { cls: 'muted' }, r.status === 'pass'
      ? `Held in ${explored} interleavings (${exhaustive ? 'all of them' : 'a sample; more exist'}).`
      : `Failed in interleaving ${explored}.`));
  }
  if (r.trace && r.trace.length) detail.push(h('div', {}, 'Order of events: ', h('span', { cls: 'mono' }, r.trace.join('  →  '))));
  if (r.stdout) detail.push(h('div', {}, 'Printed'), h('pre', {}, r.stdout));
  const why = {
    timeout: 'Your code ran out of time. Look for a loop that never ends, or for work that grows too fast with the input.',
    memory_limit: 'Your code used more memory than the limit.',
    output_limit: 'Your code returned more data than can be checked.',
    deadlock: 'Every task is waiting, and nothing is left that could wake one up.',
    crashed: 'The Python process ended before it answered.',
    invalid_case: 'The reference solution cannot run this case, so these inputs are outside the rules of the exercise.',
  }[r.status];
  if (why) detail.push(h('p', {}, why));
  if (!detail.length) detail.push(h('p', { cls: 'muted' }, 'Not recorded for this submission.'));
  return h('details', { cls: 'case', open },
    h('summary', {}, h('span', { cls: 'grow' }, r.name, r.hidden ? h('span', { cls: 'muted' }, '  hidden') : null), verdict(r.status), h('span', { cls: 'muted' }, `${r.ms} ms`)),
    h('div', {}, detail));
}

/** "Case 1", "Case 2" ... as tabs, with any extra buttons after them. With `remove`, each tab has an × on hover. */
function caseBar(items, selected, choose, extra = [], remove) {
  return h('div', { cls: 'casebar' }, items.map((item, i) => h('span', { cls: 'casetab' },
    h('button', { 'aria-pressed': String(i === selected), onclick: () => choose(i) }, item.mark ? h('span', { cls: item.mark }, '● ') : null, item.label),
    remove && items.length > 1 ? h('button', { cls: 'x', 'aria-label': `Delete ${item.label}`, onclick: () => remove(i) }, '×') : null)), extra);
}

/** A case as LeetCode-style input fields: one per parameter for a single function call, else operations and arguments. */
function caseFields(ex, c) {
  const steps = caseSteps(ex, c);
  const list = (values) => `[${values.map(py).join(', ')}]`;
  if (ex.entry.kind === 'function' && steps.length === 1 && steps[0].call === ex.entry.name && !steps[0].on) {
    return { params: (steps[0].args || []).map(py) };
  }
  const calls = steps.map((s) => ('advance' in s ? ['advance', [s.advance]] : [`${s.on ? s.on + '.' : ''}${s.call}`, s.args || []]));
  if (ex.entry.kind === 'class') calls.unshift([ex.entry.name, c.init || []]);
  return { ops: JSON.stringify(calls.map((x) => x[0])), args: `[${calls.map((x) => list(x[1])).join(', ')}]` };
}

/** The result of a run, one case at a time, opening at the first that failed. */
function runCases(ex, cases) {
  const box = h('div');
  const show = (n) => box.replaceChildren(
    caseBar(cases.map((c) => ({ label: c.name, mark: c.status === 'pass' ? 'good' : 'bad' })), n, show),
    resultCase(ex, cases[n], true));
  show(Math.max(cases.findIndex((c) => c.status !== 'pass'), 0));
  return box;
}

// --- library ---------------------------------------------------------------------------------

let poll;

function sessionCard(state, refresh, next, fresh) {
  const { session: s, agent, prompt, harder_than: harderThan, inbox, inbox_path: inboxPath } = state;
  const status = s && s.status;
  const problem = h('p', { cls: 'error-text', role: 'alert' });
  const act = (path) => async (event) => {
    event.target.disabled = true;
    problem.textContent = '';
    try {
      const done = await api(path, {});
      const rejected = path === '/inbox' ? done.filter((r) => !r.published) : [];
      await refresh();
      if (rejected.length) document.getElementById('inbox-problem').textContent = rejected.map((r) => `${r.file}\n- ${r.errors.join('\n- ')}`).join('\n');
    } catch (e) { problem.textContent = e.message; event.target.disabled = false; }
  };
  const start = h('button', { cls: 'primary', onclick: act('/session') }, 'Start a practice session');
  const content = [];
  if (status === 'running') {
    content.push(h('h1', {}, harderThan ? `${s.detail} is looking for a harder version of ${harderThan}` : `${s.detail} is preparing your exercise`), h('p', { cls: 'muted', role: 'status' }, harderThan ? 'It writes and validates one, or tells you that this problem has none worth doing. This can take several minutes. You can keep practising meanwhile.' : 'It reads your history and repositories, then writes and validates an exercise. This can take several minutes. You can keep practising meanwhile.'),
      h('button', { onclick: act('/session/cancel') }, 'Cancel'));
  } else if (status === 'waiting') {
    content.push(h('h1', {}, 'Waiting for a coding agent'), harderThan ? h('p', {}, `You asked for a harder version of ${harderThan}.`) : null, h('p', {}, 'Give this to any coding agent on this computer. ', harderThan ? 'Its answer appears here: an exercise, or why there is none worth doing.' : 'The exercise appears here when it is published.'),
      h('pre', {}, prompt), h('div', { cls: 'row' },
        h('button', { cls: 'primary', onclick: (e) => navigator.clipboard.writeText(prompt).then(() => { e.target.textContent = 'Copied'; }) }, 'Copy prompt'),
        h('button', { onclick: act('/session/cancel') }, 'Cancel'),
        h('span', { cls: 'muted' }, 'To start one from here, see integrations/ in the README.')));
  } else if (status === 'ready') {
    content.push(h('h1', {}, 'Your exercise is ready'), s.reason ? h('p', {}, s.reason) : null,
      h('div', { cls: 'row' }, h('button', { cls: 'primary', onclick: () => { location.hash = `#/e/${s.exercise_id}`; } }, 'Open exercise'), h('button', { onclick: act('/session') }, 'Start another session')));
  } else {
    const ask = [h('p', { cls: 'muted' }, `${agent || 'Your coding agent'} looks at your history and repositories, then picks an exercise or writes a new one.`), start];
    if (next) {
      content.push(nextCard(next, fresh ? 'Start here' : 'Next for you'), h('details', { style: 'margin-top:14px' }, h('summary', { cls: 'muted' }, 'Or ask your coding agent for a new exercise'), ask));
    } else content.push(h('h1', {}, fresh ? 'Get your first exercise' : 'Nothing is open or due'), ask);
    if (status === 'none') content.unshift(h('p', {}, h('strong', {}, `No harder version of ${harderThan}. `), s.reason));
    if (status === 'failed') content.push(h('p', {}, 'The last session did not produce an exercise.'), h('pre', { cls: 'error-text' }, s.detail));
  }
  if (inbox.length) {
    content.push(h('div', { cls: 'row', style: 'margin-top:14px' }, h('span', { cls: 'grow' }, `${inbox.length} file${inbox.length > 1 ? 's' : ''} in `, h('code', {}, inboxPath)), h('button', { onclick: act('/inbox') }, 'Validate and import')),
      h('p', { cls: 'error-text', id: 'inbox-problem', role: 'alert' }));
  }
  return h('section', { cls: 'card session', 'aria-live': 'polite' }, content, problem);
}

async function library() {
  const filter = { difficulty: '', status: '', topic: '' };
  const study = { subject: '', prompt: '' };  // kept while the page redraws
  const page = h('div', { cls: 'page' });
  view.replaceChildren(page);

  async function refresh() {
    const [state, exercises, repos, next] = await Promise.all([api('/session'), api('/exercises'), api('/repos'), api('/next')]);
    const done = (e) => e.status.startsWith('solved');
    if (!page.isConnected) return;
    const rows = h('tbody');
    const fill = () => {
      const shown = exercises.filter((e) => (!filter.difficulty || e.difficulty === filter.difficulty) && (!filter.status || e.status === filter.status) && (!filter.topic || e.topics.some((t) => t.id === filter.topic))).sort((a, b) => done(a) - done(b) || byLevel(a, b));
      rows.replaceChildren(...shown.map((e) => {
        const [mark, colour, label] = SOLVED[e.status];
        return h('tr', {}, h('td', { cls: colour, title: label, 'aria-label': label }, mark), h('td', {}, h('a', { href: `#/e/${e.id}` }, e.title), e.task === 'fix' ? [' ', h('span', { cls: 'tag' }, 'debugging')] : null, familyTag(e)),
          h('td', { cls: 'muted nowrap' }, e.repo), h('td', { cls: e.difficulty }, e.difficulty));
      }));
      if (!shown.length) rows.append(h('tr', {}, h('td', { colspan: 4, cls: 'muted' }, exercises.length ? 'No exercise matches these filters.' : 'No exercises yet. Start a practice session to get the first one.')));
    };
    const choose = (key, all, options) => h('select', { 'aria-label': `Filter by ${key}`, onchange: (e) => { filter[key] = e.target.value; fill(); } },
      h('option', { value: '' }, all), options.map(([v, label]) => h('option', { value: v, selected: filter[key] === v }, label)));
    fill();

    const path = h('input', { cls: 'grow mono', placeholder: '/path/to/a/git/repository', 'aria-label': 'Repository path', id: 'repo-path' });
    const problem = h('p', { cls: 'error-text', role: 'alert' });
    const connect = async (event) => {
      event.preventDefault();
      try { await api('/repos', { path: path.value }); await refresh(); } catch (e) { problem.textContent = e.message; }
    };
    const topicNames = [...new Map(exercises.flatMap((e) => e.topics).map((t) => [t.id, t.name]))].sort((a, b) => a[1].localeCompare(b[1]));

    const subject = h('input', { cls: 'grow', placeholder: 'A book, an article with its address, or a topic', 'aria-label': 'A book, article or topic', value: study.subject, oninput: (e) => { study.subject = e.target.value; } });
    const studyProblem = h('p', { cls: 'error-text', role: 'alert' });
    const studyBox = h('div', { 'aria-live': 'polite' });
    const showPrompt = () => studyBox.replaceChildren(...(study.prompt ? [h('p', {}, 'Give this to any coding agent on this computer. It researches the source and adds exercises.'), h('pre', {}, study.prompt), copyButton(study.prompt)] : []));
    const ask = async (event) => {
      event.preventDefault();
      studyProblem.textContent = '';
      try { study.prompt = (await api('/study', { subject: subject.value })).prompt; showPrompt(); } catch (e) { studyProblem.textContent = e.message; }
    };
    showPrompt();
    const fresh = exercises.every((e) => e.status === 'new');
    page.replaceChildren(
      fresh ? h('p', { cls: 'intro' }, 'CodeProbe turns mechanisms from your own repositories, and from books, articles and topics, into small exercises. Read the task, write Python, run it, submit. When you pass, you see the solution, what to take from it, and what to do next.') : '',
      sessionCard(state, refresh, next, fresh),
      h('div', { cls: 'row filters' }, h('h2', {}, 'Exercises'),
        choose('difficulty', 'Any difficulty', [['easy', 'Easy'], ['medium', 'Medium'], ['hard', 'Hard']]),
        choose('status', 'Any status', Object.entries(SOLVED).map(([k, v]) => [k, v[2]])),
        topicNames.length ? choose('topic', 'Any topic', topicNames) : null),
      h('table', {}, h('thead', {}, h('tr', {}, h('th', { 'aria-label': 'Status' }), ['Title', 'Source', 'Difficulty'].map((t) => h('th', {}, t)))), rows),
      h('h2', {}, 'Sources'),
      h('div', { cls: 'card' },
        repos.map((r) => h('div', { cls: 'row' }, h('strong', {}, r.name), r.kind === 'repository' ? h('span', { cls: 'mono muted grow' }, r.path) : h('span', { cls: 'muted grow' }, r.kind),
          r.problem ? h('span', { cls: 'bad' }, r.problem) : h('span', { cls: 'muted' }, r.concepts ? `${r.concepts} concepts${r.commits_since_analysis ? `, ${r.commits_since_analysis} commits behind` : ''}` : 'not analysed yet'))),
        h('form', { cls: 'row', onsubmit: connect, style: repos.length ? 'margin-top:12px' : '' }, path, h('button', {}, 'Connect')), problem,
        h('form', { cls: 'row', onsubmit: ask, style: 'margin-top:12px' }, subject, h('button', {}, 'Get the prompt')), studyProblem, studyBox));
    clearTimeout(poll);
    if (state.session && ['waiting', 'running'].includes(state.session.status)) {
      const again = async () => {
        if (!page.isConnected) return;
        const next = await api('/session').catch(() => null);
        if (next && (next.session?.status !== state.session.status || next.inbox.length !== state.inbox.length)) return refresh();
        poll = setTimeout(again, 3000);
      };
      poll = setTimeout(again, 3000);
    }
  }
  await refresh();
}

// --- topics ----------------------------------------------------------------------------------

const EXPLORED = { yes: ['explored', 'good'], partly: ['partly explored', 'warn'], no: ['not explored yet', 'muted'] };

function topicCard(topic, names) {
  const exercises = topic.concepts.flatMap((c) => c.exercises);
  const solved = exercises.filter((e) => e.status === 'solved').length;
  const thin = topic.concepts.filter((c) => !c.exercises.length && !c.also_in.length && !c.no_exercise).length;
  const [label, colour] = EXPLORED[topic.explored] || ['', 'muted'];
  return h('details', { cls: 'case topic' },
    h('summary', {}, h('strong', { cls: 'grow' }, topic.name),
      h('span', {}, exercises.length ? `${solved} of ${exercises.length} solved` : 'no exercises'),
      h('span', { cls: 'muted' }, count(topic.concepts.length, 'concept') + (thin ? `, ${thin} without an exercise` : '')),
      h('span', { cls: colour }, label)),
    h('div', {},
      topic.code_files ? h('p', { cls: 'muted' }, `${count(topic.code_files, 'code file')} in `, topic.paths.map((p) => [h('code', {}, p), ' ']), `; concepts cite ${topic.files_cited}.`) : null,
      topic.note ? h('p', { cls: 'muted' }, topic.note) : null,
      topic.concepts.length ? h('table', {}, h('tbody', {}, topic.concepts.map((c) => h('tr', {},
        h('td', {}, h('strong', {}, c.name), c.prerequisites.length ? h('div', { cls: 'muted' }, `builds on ${c.prerequisites.map((p) => names[p]).join(', ')}`) : null),
        h('td', {}, c.exercises.length ? c.exercises.map((e) => {
          return h('div', { cls: 'exercise' }, exerciseLink(e),
            h('div', { cls: 'muted' }, `${count(e.hidden_cases, 'hidden case')}${e.requirements ? ` for ${count(e.requirements, 'rule')}` : ''}${e.mutants_rejected ? `, ${e.mutants_rejected.join(' of ')} broken versions rejected` : ''}`));
        }) : c.also_in.length ? h('span', { cls: 'muted' }, 'Also practised in ', c.also_in.map((e, i) => [i ? ', ' : '', h('a', { href: `#/e/${e.id}` }, e.title)])) : h('span', { cls: 'muted' }, c.no_exercise ? `Left out: ${c.no_exercise}` : 'No exercise yet')))))) : h('p', { cls: 'muted' }, 'No concepts recorded.')));
}

/** The learner's view: the topics there are exercises for, by group. */
async function topics() {
  const [{ topics: vocabulary, sources }, exercises] = await arrived(Promise.all([api('/topics'), api('/exercises')]));
  const of = (id) => exercises.filter((e) => e.topics.some((t) => t.id === id));
  const used = vocabulary.filter((t) => of(t.id).length);
  const bare = exercises.filter((e) => !e.topics.length).sort(byLevel);
  view.replaceChildren(h('div', { cls: 'page' }, h('h1', {}, 'Topics'),
    used.length ? [h('p', { cls: 'muted' }, 'The same topic turns up in different places.'),
      [...new Set(used.map((t) => t.group))].map((group) => [h('h2', {}, group), h('ul', {}, used.filter((t) => t.group === group).map((t) => {
        const mine = of(t.id);
        return h('li', {}, h('a', { href: `#/topic/${t.id}` }, t.name), h('span', { cls: 'muted' }, `  ${mine.filter((e) => e.status.startsWith('solved')).length} of ${mine.length} solved`));
      }))])] : h('p', { cls: 'muted' }, 'No exercise names a topic yet.'),
    bare.length ? h('details', { cls: 'case' }, h('summary', {}, `${count(bare.length, 'exercise')} without a topic`), h('div', {}, bare.map((e) => h('div', {}, exerciseLink(e))))) : null,
    h('h2', {}, 'What the library covers'),
    sources.length ? [h('p', { cls: 'muted' }, 'For extending it: the areas of each source, how far an agent has read them, and what has no exercise.'),
      sources.map((r) => {
        const names = Object.fromEntries(r.topics.flatMap((t) => t.concepts.map((c) => [c.id, c.name])));
        const domains = [...new Set(r.topics.map((t) => t.domain))];
        const unclaimed = Object.entries(r.unclaimed);
        return h('details', { cls: 'case' }, h('summary', {}, h('strong', { cls: 'grow' }, r.repo), h('span', { cls: 'muted' }, `${r.kind === 'repository' ? '' : `${r.kind}, `}${count(r.topics.length, 'area')}, ${count(Object.keys(names).length, 'concept')}`)), h('div', {},
          r.references.length ? [h('h3', {}, 'Read from'), h('ul', {}, r.references.map((x) => referenceItem(x)))] : null,
          domains.map((d) => [h('h3', {}, d), r.topics.filter((t) => t.domain === d).map((t) => topicCard(t, names))]),
          unclaimed.length ? h('details', { cls: 'case' }, h('summary', {}, h('span', { cls: 'grow' }, 'Code outside every area'), h('span', { cls: 'muted' }, `${unclaimed.reduce((n, [, k]) => n + k, 0)} of ${r.code_files} files`)),
            h('div', {}, h('ul', {}, unclaimed.map(([dir, n]) => h('li', {}, h('code', {}, dir), ` ${n}`))))) : null,
          h('h3', {}, 'Extend this library'), h('p', {}, 'Give this to any coding agent on this computer. It adds exercises where the library is thin.'),
          h('pre', {}, r.prompt), copyButton(r.prompt)));
      })] : h('p', { cls: 'muted' }, 'Sources appear once an agent has analysed one.')));
}

async function topicPage(id) {
  const [{ topics: vocabulary }, exercises] = await arrived(Promise.all([api('/topics'), api('/exercises')]));
  const topic = vocabulary.find((t) => t.id === id);
  if (!topic) throw new Error(`There is no topic called ${id}.`);
  const mine = exercises.filter((e) => e.topics.some((t) => t.id === id)).sort(byLevel);
  const related = vocabulary.filter((t) => (topic.related || []).includes(t.id));
  view.replaceChildren(h('div', { cls: 'page' }, h('p', {}, h('a', { href: '#/topics' }, 'Topics'), h('span', { cls: 'muted' }, ` / ${topic.group}`)),
    h('h1', {}, topic.name), h('p', { cls: 'intro' }, topic.about),
    (topic.aliases || []).length ? h('p', { cls: 'muted' }, `Also called: ${topic.aliases.join(', ')}.`) : null,
    related.length ? h('p', {}, 'Related: ', topicLinks(related)) : null,
    mine.length ? h('table', {}, h('thead', {}, h('tr', {}, ['Exercise', 'Source', 'Other topics'].map((t) => h('th', {}, t)))),
      h('tbody', {}, mine.map((e) => h('tr', {}, h('td', {}, exerciseLink(e)), h('td', { cls: 'muted' }, e.repo), h('td', {}, topicLinks(e.topics.filter((t) => t.id !== id)))))))
      : h('p', { cls: 'muted' }, 'No exercise in this topic yet.')));
}

// --- progress --------------------------------------------------------------------------------

async function progress() {
  const { concepts, history } = await arrived(api('/progress'));
  const tried = concepts.filter((c) => c.status !== 'never_practised');
  const open = concepts.filter((c) => c.status === 'never_practised' && c.exercises.length);
  const links = (c) => c.exercises.map((e) => h('div', {}, exerciseLink(e)));
  view.replaceChildren(h('div', { cls: 'page' },
    h('h1', {}, 'Progress'),
    h('p', { cls: 'muted' }, 'What your submissions show, weakest first. Passing tests is evidence of practice, not proof of production correctness.'),
    h('table', {}, h('thead', {}, h('tr', {}, ['Concept', 'Evidence', 'Exercises', 'Submissions', 'Help used', 'Next review'].map((t) => h('th', {}, t)))),
      h('tbody', {}, tried.length ? tried.map((c) => h('tr', {},
        h('td', {}, h('strong', {}, c.name), h('div', { cls: 'muted' }, c.repo)), h('td', { cls: `nowrap ${EVIDENCE[c.status][1]}` }, EVIDENCE[c.status][0]),
        h('td', {}, links(c)), h('td', { cls: 'nowrap' }, `${c.facts.submissions - c.facts.failed_submissions} of ${c.facts.submissions} accepted`),
        h('td', { cls: 'nowrap' }, [c.facts.hints_used ? count(c.facts.hints_used, 'hint') : '', c.facts.solutions_revealed ? 'solution' : ''].filter(Boolean).join(', ') || 'none'), h('td', { cls: 'nowrap' }, c.facts.review_due || '')))
        : h('tr', {}, h('td', { colspan: 6, cls: 'muted' }, 'Nothing submitted yet. ', h('a', { href: '#/' }, 'Start with the suggested exercise.'))))),
    open.length ? h('details', { cls: 'case' }, h('summary', {}, `${count(open.length, 'concept')} not practised yet`),
      h('div', {}, h('table', {}, h('tbody', {}, open.map((c) => h('tr', {}, h('td', {}, c.name), h('td', {}, links(c)))))))) : null,
    h('h2', {}, 'History'),
    h('table', {}, h('thead', {}, h('tr', {}, ['When', 'Exercise', 'Result', 'Passed', 'Time'].map((t) => h('th', {}, t)))),
      h('tbody', {}, history.length ? history.map((a) => h('tr', {}, h('td', { cls: 'nowrap muted' }, a.at), h('td', {}, h('a', { href: `#/e/${a.exercise}` }, a.exercise)),
        h('td', { cls: 'nowrap' }, verdict(a.status)), h('td', { cls: 'nowrap' }, a.total ? `${a.passed} / ${a.total}` : ''), h('td', { cls: 'nowrap' }, `${a.minutes} min`)))
        : h('tr', {}, h('td', { colspan: 5, cls: 'muted' }, 'Nothing yet.')))))); 
}

// --- solving ---------------------------------------------------------------------------------

const monacoReady = new Promise((resolve) => {
  require.config({ paths: { vs: '/vendor/monaco/vs' } });
  require(['vs/editor/editor.main'], resolve);
});
const dark = matchMedia('(prefers-color-scheme: dark)');
const setTheme = () => monaco.editor.setTheme(dark.matches ? 'vs-dark' : 'vs');
dark.addEventListener('change', () => monacoReady.then(setTheme));

function tabs(items, end) {
  const body = h('div', { cls: 'body', role: 'tabpanel', tabindex: 0 });
  const bar = h('div', { cls: 'tabs', role: 'tablist' });
  const show = async (name) => {
    for (const b of bar.querySelectorAll('button')) b.setAttribute('aria-selected', b.dataset.tab === name);
    const content = await items[name]();
    if (bar.querySelector('[aria-selected=true]').dataset.tab === name) body.replaceChildren(...[content].flat(Infinity).filter((c) => c));
  };
  bar.append(...Object.keys(items).map((name) => h('button', { role: 'tab', 'data-tab': name, onclick: () => show(name) }, name)), ...(end ? [end] : []));
  return { bar, body, show };
}

function gutter(direction, container, property) {
  const apply = (percent) => {
    const value = Math.min(75, Math.max(15, percent));
    container.style.setProperty(property, `${value}%`);
    localStorage.setItem(`split${property}`, value);
  };
  const saved = Number(localStorage.getItem(`split${property}`));
  if (saved) apply(saved);
  const column = direction === 'col';
  const el = h('div', { cls: `gutter ${direction}`, role: 'separator', tabindex: 0, 'aria-label': 'Resize panes', 'aria-orientation': column ? 'vertical' : 'horizontal',
    onpointerdown: (e) => el.setPointerCapture(e.pointerId),
    onpointermove: (e) => {
      if (!el.hasPointerCapture(e.pointerId)) return;
      const box = container.getBoundingClientRect();
      apply(column ? (e.clientX - box.left) / box.width * 100 : (box.bottom - e.clientY) / box.height * 100);
    },
    onkeydown: (e) => {
      const now = Number(localStorage.getItem(`split${property}`)) || (column ? 42 : 36);
      const by = { ArrowLeft: -3, ArrowRight: 3, ArrowUp: 3, ArrowDown: -3 }[e.key];
      if (by) { e.preventDefault(); apply(now + by); }
    } });
  return el;
}

/** The same problem in a harder world: the versions there are, or why there is none, or a way to ask for one. */
function furtherCard(ex) {
  const { harder, none } = ex.further;
  const problem = h('p', { cls: 'error-text', role: 'alert' });
  const ask = async (event) => {
    event.target.disabled = true;
    try { await api('/session', { harder_than: ex.id }); location.hash = '#/'; } catch (e) { problem.textContent = e.message; event.target.disabled = false; }
  };
  return h('div', { cls: 'further' }, h('h3', {}, 'Go further with this problem'),
    harder.length ? harder.map((e) => [h('p', {}, exerciseLink(e)), h('p', {}, 'What changes: ', markdownInline(e.adds))])
      : [h('p', { cls: 'muted' }, none === true ? 'An agent found that this problem needs no harder version. The reason opens with the solution, because it may give the approach away.' : none ? ['This problem is complete as it is: ', none] : 'There is no harder version yet. An agent can look for one; not every problem has one.'),
        h('button', { onclick: ask }, none ? 'Ask again' : 'Ask for a harder version')], problem);
}

// One entry per direction: as stored here, and seen from the other side.
const RELATION = {
  same_idea: ['Same idea, another setting'], less_explicit: ['Same technique, fewer cues', 'Same technique, stated more openly'],
  adjacent: ['A neighbouring idea'], contrast: ['Looks alike, needs another approach'], combines: ['Needs this idea and more', 'One part of this, on its own'],
};

/** Other problems with related reasoning. */
function similarCard(similar) {
  if (!similar.length) return null;
  return h('div', {}, h('h3', {}, 'Similar problems'), similar.map((s) => h('div', { cls: 'exercise' },
    h('div', {}, exerciseLink(s)), h('p', {}, h('strong', {}, RELATION[s.kind].at(s.incoming ? -1 : 0)), '. ', markdownInline(s.why)))));
}

/** A file or a commit behind an exercise, fetched when it is first opened. */
function original(path, label) {
  const box = h('div');
  let asked = false;
  return h('details', { cls: 'case', ontoggle: async (event) => {
    if (!event.target.open || asked) return;
    asked = true;
    box.replaceChildren(h('p', { cls: 'muted' }, 'Loading…'));
    try {
      const o = await api(path);
      const lines = o.text.split('\n');
      const mark = h('mark', {}, lines[o.line - 1] || ' ');
      const text = h('pre', { cls: 'file', tabindex: 0, 'aria-label': o.title }, lines.slice(0, o.line - 1).map((l) => `${l}\n`).join(''), mark, `\n${lines.slice(o.line).join('\n')}`);
      box.replaceChildren(h('p', { cls: 'muted' }, o.title, ' ', external(o.url, 'On GitHub')), text);
      text.scrollTop = mark.offsetTop - 40;
    } catch (e) {
      asked = false;
      box.replaceChildren(h('p', { cls: 'error-text' }, e.message));
    }
  } }, h('summary', {}, label), box);
}

/** Something to read: where it is, why open it, and whether the learner can. `open` shows the original in the app. */
function referenceItem(r, open, note) {
  return h('li', {}, external(r.url, r.title) || h('strong', {}, r.title), h('span', { cls: 'muted' }, [r.author, r.locator].filter(Boolean).map((x) => `, ${x}`)),
    r.why ? h('div', {}, markdownInline(r.why)) : null, note ? h('div', { cls: 'muted' }, note) : null,
    r.access ? h('div', { cls: 'muted' }, `Access: ${r.access}`) : null, open ? original(open, 'Open the original') : null);
}

const openable = (id, r) => (['file', 'commit'].includes(r.kind) ? `/exercises/${id}/reference/${r.id}` : null);

const CLAIM = { documented: 'Documented', inferred: 'Inferred from the evidence', plausible: 'Plausible, not confirmed', unknown: 'Not known' };
const RULE = { source: 'from the source', inferred: 'follows from it', introduced: 'added for the exercise' };

const FIELD = { explanation: 'this explanation', takeaway: '“Take this along”', abstraction: 'the notes on the source' };

/** Somebody who read the old wording should find out what was wrong with it. */
function corrected(corrections) {
  return corrections.length ? h('details', { cls: 'case' }, h('summary', {}, `Corrected since it was published (${corrections.length})`),
    h('ul', {}, corrections.map((c) => h('li', {}, `${c.on}, in ${FIELD[c.field]}: `, h('del', {}, c.was), c.now ? [' ', h('ins', {}, c.now)] : null, h('div', { cls: 'muted' }, c.why))))) : null;
}

/** The Solution tab. An exercise without a lesson has only the older parts. */
function solutionView(id, s) {
  const refs = new Map(s.references.map((r) => [r.id, r]));
  const cited = (ids) => (ids ? h('ul', {}, ids.map((i) => refs.get(i)).filter(Boolean).map((r) => referenceItem(r, openable(id, r)))) : null);
  const part = (title, p) => [title ? h('h4', {}, title) : null, markdown(p.text), cited(p.sources), p.own ? [h('div', { cls: 'muted' }, 'Added by the author, not in a source named here:'), markdown(p.own)] : null];
  const { lesson } = s;
  const { introduced } = s.provenance;
  return [
    s.takeaway ? [h('h3', {}, 'Take this along'), markdown(s.takeaway)] : null,
    lesson ? [h('h3', {}, 'The idea'), part('The pattern', lesson.pattern), part('The insight', lesson.insight), part('What always holds', lesson.invariant)] : null,
    s.takeaway || lesson ? h('h3', {}, 'Why') : null, markdown(s.explanation), corrected(s.corrections), h('h3', {}, 'One solution'), h('pre', {}, s.code),
    lesson ? [h('h3', {}, 'Where it applies and does not'), part(null, lesson.limits),
      h('h3', {}, 'Why it exists in the original'), lesson.context.map((c) => [h('p', {}, h('span', { cls: 'tag' }, CLAIM[c.basis]), ' ', markdownInline(c.claim)), cited(c.sources)])] : null,
    s.requirements.length ? [h('h3', {}, 'What the cases check'), h('ul', {}, s.requirements.map((r) => h('li', {}, r.text, r.basis ? [' ', h('span', { cls: 'tag' }, RULE[r.basis])] : null)))] : null,
    introduced ? [h('h3', {}, 'Added to make this a problem'), h('ul', {}, introduced.map((x) => h('li', {}, x)))] : null,
    lesson && s.topics.length ? h('details', { cls: 'case' }, h('summary', {}, 'Why these topics'),
      h('div', {}, s.topics.map((t) => [h('p', {}, topicLinks([t])), h('ul', {}, t.because.map((b) => h('li', {}, b)))]))) : null,
  ];
}

/** Shown on a pass: what to take along and where to go. */
function afterCard(ex, after, showSolution) {
  return h('div', { cls: 'after' },
    after.takeaway ? [h('h3', {}, 'Take this along'), markdown(after.takeaway)] : [h('h3', {}, 'You practised'), h('ul', {}, after.objectives.map((o) => h('li', {}, o)))],
    h('p', {}, h('button', { onclick: showSolution }, 'Compare with the solution')),
    furtherCard(ex), similarCard(after.similar),
    after.next ? [h('h3', {}, 'Or a different problem'), h('p', {}, exerciseLink(after.next.exercise), h('span', { cls: 'muted' }, ` ${after.next.why}`))] : h('p', {}, 'Nothing else is open or due.'));
}

async function solve(id) {
  let [ex] = await arrived(Promise.all([api(`/exercises/${id}`), monacoReady]));
  setTheme();
  const draft = `draft:${id}`;
  const timer = `time:${id}`;
  const models = { 'solution.py': monaco.editor.createModel(localStorage.getItem(draft) ?? ex.starter_code, 'python') };
  if (ex.support_code) models['support.py'] = monaco.editor.createModel(ex.support_code, 'python');
  models['solution.py'].onDidChangeContent(() => localStorage.setItem(draft, models['solution.py'].getValue()));

  /** The accepted code of the original. What was written here already is only replaced on request. */
  const startFromMine = () => {
    const now = models['solution.py'].getValue();
    if (now !== ex.starter_code && now !== ex.original.code && !confirm('Replace your code with your solution to the original?')) return;
    models['solution.py'].setValue(ex.original.code);
    openFile('solution.py');
    editor.focus();
  };

  // --- statement side
  const left = tabs({
    Description: () => {
      const [, colour, label] = SOLVED[ex.status];
      return [h('h1', {}, ex.title), h('p', {}, h('span', { cls: ex.difficulty }, ex.difficulty), ' ', ex.status !== 'new' ? h('span', { cls: `tag ${colour}` }, label) : null, familyTag(ex), ex.concurrent ? h('span', { cls: 'tag' }, 'concurrent') : null, ex.task === 'fix' ? h('span', { cls: 'tag' }, 'debugging: the code in the editor has a fault') : null),
        ex.harder ? h('div', { cls: 'original' }, h('p', {}, ex.original ? ['The same problem as ', h('a', { href: `#/e/${ex.original.id}` }, ex.original.title), ', in a harder world. '] : null, h('strong', {}, 'What changes: '), markdownInline(ex.adds)),
          ex.original && ex.original.code ? h('button', { onclick: startFromMine }, 'Start from my solution') : null,
          ex.original && !ex.original.status.startsWith('solved') ? h('p', { cls: 'muted' }, 'You have not solved that one yet. This one stands on its own, so you can start with either.') : null) : null,
        markdown(ex.statement), h('h3', {}, 'Examples'),
        ex.examples.map((c, i) => h('div', {}, h('p', {}, h('strong', {}, `${i + 1}. `), c.name), caseBody(ex, c), c.explanation ? h('p', { cls: 'muted' }, markdownInline(c.explanation)) : null)),
        h('h3', {}, 'Constraints'), h('ul', {}, ex.constraints.map((c) => h('li', {}, markdownInline(c))), h('li', {}, `${ex.time_limit_s || 2} s CPU and ${ex.memory_mb || 256} MB per case`)),
        ex.support_code ? h('p', { cls: 'muted' }, 'Provided code is in the support.py tab. Import from it with ', h('code', {}, 'from support import ...')) : null,
        ex.topics.length ? h('details', { cls: 'case', open: ex.solution_open }, h('summary', {}, 'Topics'), h('div', {}, topicLinks(ex.topics))) : null,
        furtherCard(ex), similarCard(ex.similar)];
    },
    Hints: () => [h('p', { cls: 'muted' }, 'Hints are recorded. A solve within a day of using one does not count as unaided.'),
      h('ol', {}, ex.hints.map((t) => h('li', {}, markdown(t)))),
      ex.hints.length < ex.hint_count ? h('button', { onclick: async () => { ex.hints = (await api(`/exercises/${id}/hint`, {})).hints; left.show('Hints'); } }, `Show hint ${ex.hints.length + 1} of ${ex.hint_count}`) : h('p', { cls: 'muted' }, 'No more hints.')],
    Attempts: async () => {
      const past = await api(`/exercises/${id}/attempts`);
      return past.length ? past.map((a) => h('details', { cls: 'case' },
        h('summary', {}, h('span', { cls: 'grow' }, verdict(a.status)), a.result && a.result.total ? h('span', {}, `${a.result.passed} / ${a.result.total}`) : null, h('span', { cls: 'muted' }, when(a.created))),
        h('div', {}, ((a.result && a.result.cases) || []).map((c) => resultCase(ex, c, c.status !== 'pass', useCase)), h('pre', {}, a.code), h('button', { onclick: () => { models['solution.py'].setValue(a.code); editor.focus(); } }, 'Load into editor')))) : h('p', { cls: 'muted' }, 'No attempts yet.');
    },
    Solution: async () => {
      if (!ex.solution_open) {
        return [h('p', {}, 'Opens when you solve the exercise. You can also open it now; that is recorded, and a solve within a day will not count as unaided.'),
          h('button', { onclick: async () => { await api(`/exercises/${id}/solution`, {}); ex.solution_open = true; left.show('Solution'); } }, 'Give up and show the solution')];
      }
      return solutionView(id, await api(`/exercises/${id}/solution`, {}));
    },
    Source: async () => {
      const s = ex.solution_open ? await api(`/exercises/${id}/solution`, {}) : null;
      const from = s ? s.provenance : ex.provenance;
      const refs = new Map((s || ex).references.map((r) => [r.id, r]));
      const source = (x, n) => {
        const r = refs.get(x.ref);
        if (r) return referenceItem(r, s && openable(id, r), x.note);
        return h('li', {}, h('code', {}, x.file || x.ref), ' ', x.symbol ? h('code', {}, x.symbol) : null, x.note ? h('div', { cls: 'muted' }, x.note) : null,
          s && x.file ? original(`/exercises/${id}/source/${n}`, `Open ${x.file}`) : null);
      };
      return [h('h3', {}, 'You practise'), h('ul', {}, ex.learning_objectives.map((o) => h('li', {}, o))), h('p', {}, ex.concepts.map((c) => h('span', { cls: 'tag' }, c))),
        h('h3', {}, 'Where it comes from'), h('p', {}, h('strong', {}, from.repo), from.commit ? [' at ', h('code', {}, from.commit.slice(0, 10))] : null), h('ul', {}, from.sources.map(source)),
        from.abstraction ? markdown(from.abstraction) : h('p', { cls: 'muted' }, 'What these places do, and what the exercise leaves out, opens with the solution.'),
        ex.variant_of ? h('p', {}, 'Variation of ', h('a', { href: `#/e/${ex.variant_of}` }, ex.variant_of)) : null,
        ex.generated_by ? h('p', { cls: 'muted' }, `Written by ${ex.generated_by}, validated by CodeProbe.`) : null];
    },
  });

  // --- editor side
  const host = h('div', { id: 'editor' });
  const editorTabs = h('div', { cls: 'tabs', role: 'tablist' });
  const openFile = (name) => {
    editor.setModel(models[name]);
    editor.updateOptions({ readOnly: name !== 'solution.py' });
    for (const b of editorTabs.querySelectorAll('[role=tab]')) b.setAttribute('aria-selected', b.textContent === name);
  };
  const time = h('span', { cls: 'end muted', title: 'Time on this exercise' });
  editorTabs.append(...Object.keys(models).map((name) => h('button', { role: 'tab', onclick: () => openFile(name) }, name)),
    h('button', { onclick: () => { if (confirm('Replace your code with the code you started from?')) models['solution.py'].setValue(ex.starter_code); } }, 'Reset'), time);
  const results = h('div', { cls: 'body', 'aria-live': 'polite' }, h('p', { cls: 'muted' }, 'Run checks your test cases. Submit checks the examples and ', String(ex.hidden_count), ' hidden cases.'));
  // --- the test cases Run uses, kept in this browser. They start as the examples: {example: i} until edited, then {text}.
  const store = `testcases:${id}`;
  const defaults = () => ex.examples.map((_, i) => ({ example: i }));
  let cases;
  try { cases = JSON.parse(localStorage.getItem(store)); } catch { /* start from the examples */ }
  if (!Array.isArray(cases) || !cases.length) cases = defaults();
  let selected = 0;
  const save = () => localStorage.setItem(store, JSON.stringify(cases));
  const shown = (c) => ('revealed' in c ? c : ex.examples[c.example]);
  cases = cases.filter((c) => c && ('ops' in c || 'params' in c || 'revealed' in c || ex.examples[c.example]));
  if (!cases.length) cases = defaults();
  const typed = (c) => 'ops' in c || 'params' in c;
  const typable = (c) => typed(c) || ('example' in c && !caseSteps(ex, shown(c)).some((s) => s.race));
  /** Labelled inputs for one case. The first edit turns an example into a case of your own. */
  const inputs = (c) => {
    const fields = typed(c) ? c : caseFields(ex, shown(c));
    const box = (label, value, change) => h('label', { cls: 'field' }, h('span', { cls: 'muted mono' }, `${label} =`),
      h('textarea', { cls: 'mono', rows: Math.min(5, Math.ceil(value.length / 60) || 1), spellcheck: 'false', oninput: (e) => { change(e.target.value); save(); } }, value));
    const keep = (changes) => { Object.assign(fields, changes); cases[selected] = fields; };
    if (fields.params) return fields.params.map((v, i) => box(ex.params[i] || `argument ${i + 1}`, v, (now) => keep({ params: fields.params.map((old, j) => (j === i ? now : old)) })));
    return [box('operations', fields.ops, (now) => keep({ ops: now })), box('arguments', fields.args, (now) => keep({ args: now }))];
  };
  const custom = h('div', { cls: 'body' });
  const drawCases = () => {
    selected = Math.min(selected, cases.length - 1);
    const c = cases[selected];
    const redraw = () => { save(); drawCases(); };
    custom.replaceChildren(
      caseBar(cases.map((_, i) => ({ label: `Case ${i + 1}` })), selected, (i) => { selected = i; drawCases(); }, [
        cases.length < 10 ? h('button', { title: 'Add a copy of this case', 'aria-label': 'Add test case', onclick: () => { cases.push(structuredClone(cases[selected])); selected = cases.length - 1; redraw(); } }, '+') : null,
        h('button', { title: 'Back to the examples', onclick: () => { if (confirm('Replace your test cases with the examples?')) { cases = defaults(); selected = 0; redraw(); } } }, 'Reset cases'),
      ], (i) => { cases.splice(i, 1); if (i < selected) selected -= 1; redraw(); }),
      ...[typable(c) ? inputs(c) : [caseBody(ex, shown(c)), h('p', { cls: 'muted' }, 'Calls that overlap cannot be edited. You can copy or delete this case.')]].flat(),
      h('p', { cls: 'muted' }, 'Values are written as in Python. The reference solution supplies the expected values.'));
  };
  drawCases();
  /** A failed case becomes one of your test cases: as editable text, or as it is when its calls overlap. */
  const useCase = (r) => {
    const example = ex.examples.findIndex((c) => c.name === r.name);
    // The whole case, never r.rows: those stop at the first wrong step.
    const item = example >= 0 ? { example }
      : r.steps.some((s) => s.race) ? { revealed: r.name, init: r.init, steps: r.steps } : caseFields(ex, r);
    const same = cases.findIndex((c) => JSON.stringify(c) === JSON.stringify(item));
    if (same < 0 && cases.length >= 10) { alert('There are already 10 test cases. Remove one first.'); return; }
    if (same < 0) cases.push(item);
    selected = same < 0 ? cases.length - 1 : same;
    save();
    drawCases();
    panel('Testcase');
  };
  const panels = { Testcase: custom, Result: results };
  const panelBar = h('div', { cls: 'tabs', role: 'tablist' });
  const panel = (name) => {
    for (const [key, el] of Object.entries(panels)) el.hidden = key !== name;
    for (const b of panelBar.children) b.setAttribute('aria-selected', b.textContent === name);
  };
  panelBar.append(...Object.keys(panels).map((name) => h('button', { role: 'tab', onclick: () => panel(name) }, name)));
  panel('Testcase');
  const right = h('div', { cls: 'right' });
  right.append(h('section', { cls: 'pane', 'aria-label': 'Editor' }, editorTabs, host), gutter('rowwise', right, '--bottom'),
    h('section', { cls: 'pane', 'aria-label': 'Results' }, panelBar, custom, results));
  const page = h('div', { cls: 'solve' });
  page.append(h('section', { cls: 'pane', 'aria-label': 'Problem' }, left.bar, left.body), gutter('col', page, '--left'), right);
  view.replaceChildren(page);

  const editor = monaco.editor.create(host, { automaticLayout: true, minimap: { enabled: false }, fontSize: 13, wordWrap: 'on', scrollBeyondLastLine: false, tabSize: 4, padding: { top: 10 }, fixedOverflowWidgets: true, acceptSuggestionOnEnter: 'off' });

  /** The failure first: what already works matters less at that moment. */
  const submitted = (all, onUse) => {
    const bad = all.filter((c) => c.status !== 'pass');
    const good = all.filter((c) => c.status === 'pass');
    return [...bad.map((c, i) => resultCase(ex, c, i === 0, c.hidden ? onUse : null)),
      good.length ? h('details', { cls: 'case' }, h('summary', {}, count(good.length, 'passed case')), h('div', {}, good.map((c) => resultCase(ex, c, false, null)))) : ''];
  };

  // --- run and submit
  let seconds = Number(localStorage.getItem(timer)) || 0;
  const tick = setInterval(() => {
    if (!document.hidden) localStorage.setItem(timer, ++seconds);
    time.textContent = clock(seconds);
  }, 1000);
  let busy = false;
  const buttons = [];
  const go = async (kind) => {
    if (busy) return;
    busy = true;
    buttons.forEach((b) => { b.disabled = true; });
    panel('Result');
    results.replaceChildren(h('p', { cls: 'muted' }, kind === 'run' ? 'Running your test cases…' : 'Checking all cases…'));
    monaco.editor.setModelMarkers(models['solution.py'], 'run', []);
    try {
      const r = await api(`/exercises/${id}/${kind}`, { code: models['solution.py'].getValue(), elapsed_s: seconds, ...(kind === 'run' ? { cases: cases.map((c) => ('revealed' in c ? { revealed: c.revealed } : c)) } : {}) });
      if (kind === 'submit') ex = await api(`/exercises/${id}`);
      const firstBad = r.cases.findIndex((c) => c.status !== 'pass');
      results.replaceChildren(
        h('p', {}, kind === 'run' && r.status === 'accepted' ? h('span', { cls: 'verdict good' }, 'Cases passed') : verdict(r.status, 'verdict'), h('span', { cls: 'muted' }, `   ${r.passed} of ${r.total} cases passed${kind === 'submit' && r.first_failed ? `; first failure at case ${r.first_failed}` : ''}`)),
        ...(r.after ? [afterCard(ex, r.after, () => left.show('Solution'))] : []),
        ...(r.first_failed && r.cases.length < r.total ? [h('p', { cls: 'muted' }, 'Hidden cases after the first failure are not shown.')] : []),
        ...(kind === 'run' && r.status !== 'load_error' ? [runCases(ex, r.cases)] : submitted(r.cases, kind === 'submit' ? useCase : null)));
      const error = (r.cases[firstBad] || {}).error;
      if (error && error.line) monaco.editor.setModelMarkers(models['solution.py'], 'run', [{ severity: 8, message: `${error.types[0] || 'Exception'}: ${error.message}`, startLineNumber: error.line, endLineNumber: error.line, startColumn: 1, endColumn: 200 }]);
      if (kind === 'submit') {
        if (r.status === 'accepted') { seconds = 0; localStorage.removeItem(timer); }
        const current = left.bar.querySelector('[aria-selected=true]').dataset.tab;
        if (current !== 'Solution') left.show(current);
      }
    } catch (e) {
      results.replaceChildren(h('p', { cls: 'error-text' }, e.message));
    }
    busy = false;
    buttons.forEach((b) => { b.disabled = false; });
  };
  buttons.push(h('button', { onclick: () => go('run'), title: 'Cmd+Enter' }, 'Run'), h('button', { cls: 'primary', onclick: () => go('submit'), title: 'Cmd+Shift+Enter' }, 'Submit'));
  actions.replaceChildren(...buttons);
  editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => go('run'));
  editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyMod.Shift | monaco.KeyCode.Enter, () => go('submit'));

  openFile('solution.py');
  left.show('Description');
  editor.focus();
  return () => { clearInterval(tick); editor.dispose(); Object.values(models).forEach((m) => m.dispose()); };
}

function markdownInline(text) {
  const el = h('span');
  el.innerHTML = DOMPurify.sanitize(marked.parseInline(text), { FORBID_TAGS: ['style', 'form', 'img'] });
  return el;
}

// --- routing ---------------------------------------------------------------------------------

let leave;
let visit = 0;

/** What a page waits for before it draws. If the user has gone elsewhere meanwhile, this never settles, so a late page or its error cannot replace the one on the screen. */
function arrived(promise) {
  const mine = visit;
  return new Promise((ok, fail) => {
    promise.then((value) => mine === visit && ok(value), (error) => mine === visit && fail(error));
  });
}

async function route() {
  const mine = ++visit;
  clearTimeout(poll);
  if (leave) leave();
  leave = undefined;
  actions.replaceChildren();
  const hash = location.hash || '#/';
  const topic = hash.match(/^#\/topic\/([a-z0-9-]+)$/);
  for (const a of document.querySelectorAll('header nav a')) a.toggleAttribute('aria-current', a.getAttribute('href') === (topic ? '#/topics' : hash));
  const exercise = hash.match(/^#\/e\/([a-z0-9-]+)$/);
  try {
    const done = await (exercise ? solve(exercise[1]) : hash === '#/progress' ? progress() : hash === '#/topics' ? topics() : topic ? topicPage(topic[1]) : library());
    if (mine === visit) leave = done; else if (done) done();
  } catch (e) {
    view.replaceChildren(h('div', { cls: 'page' }, h('h1', {}, 'This page could not load'), h('p', { cls: 'error-text' }, e.message), h('a', { href: '#/' }, 'Back to exercises')));
  }
}

/** Arrow keys move between tabs, as the role promises. */
addEventListener('keydown', (e) => {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (!by || e.target.getAttribute?.('role') !== 'tab') return;
  const all = [...e.target.parentElement.querySelectorAll('[role=tab]')];
  const to = all[(all.indexOf(e.target) + by + all.length) % all.length];
  to.focus();
  to.click();
});
addEventListener('hashchange', route);
route();
