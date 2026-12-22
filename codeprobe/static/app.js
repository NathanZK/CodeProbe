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
  interrupted: ['Interrupted', 'muted'], running: ['Running', 'muted'],
};
const SOLVED = { new: ['', 'muted', 'Not tried'], attempted: ['◐', 'warn', 'Attempted'], solved_with_help: ['✓', 'warn', 'Solved with help'], solved: ['✓', 'good', 'Solved'] };
const EVIDENCE = { struggling: 'bad', due_for_review: 'warn', assisted: 'warn', never_practised: 'muted', independent: 'good' };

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
const raceOutcome = (o) => Object.entries(o).map(([k, v]) => `${k} ${raises(v) ? outcome(v) : '→ ' + py(v)}`).join(', ');

function expected(step) {
  if (step.race) return step.expect_any.map(raceOutcome).join('\n     or ');
  if ('expect_any' in step) return step.expect_any.map(outcome).join(' or ');
  if ('raises' in step) return `raises ${step.raises}`;
  return 'expect' in step ? py(step.expect) : null;
}

function stepLines(step, row) {
  const lines = [];
  if ('advance' in step) return [h('div', { cls: 'muted' }, `# ${step.advance} seconds pass`)];
  if (step.race) {
    lines.push(h('div', { cls: 'muted' }, '# at the same time, in every interleaving'));
    for (const [name, call] of Object.entries(step.race)) lines.push(h('div', {}, `${name}: ${callText(call)}`));
  } else lines.push(h('div', {}, callText(step)));
  const want = expected(step);
  if (want !== null) lines.push(h('div', { cls: 'muted' }, `  => ${want}`));
  if (row && !row.ok) {
    const got = 'got' in row ? (step.race ? raceOutcome(row.got) : outcome(row.got)) : 'no answer';
    lines.push(h('div', { cls: 'bad' }, `  your code: ${got}`));
  }
  return lines;
}

function caseSteps(ex, c) {
  return c.steps || [{ call: ex.entry.name, ...Object.fromEntries(['args', 'expect', 'raises', 'expect_any'].filter((k) => k in c).map((k) => [k, c[k]])) }];
}

function caseBody(ex, c, rows) {
  const head = c.init && c.init.length ? [h('div', {}, `${ex.entry.name}(${c.init.map(py).join(', ')})`)] : [];
  const steps = rows ? rows.map((r) => stepLines(r.step, r)) : caseSteps(ex, c).map((s) => stepLines(s));
  return h('div', { cls: 'steps' }, head, steps);
}

function resultCase(ex, r, open) {
  const source = ex.examples.find((c) => c.name === r.name);
  const detail = [];
  if (r.feedback) detail.push(h('p', {}, r.feedback));
  if (r.rows && r.rows.length && source) detail.push(caseBody(ex, source, r.rows));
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
  if (r.stdout) detail.push(h('div', {}, 'Output'), h('pre', {}, r.stdout));
  const why = {
    timeout: 'Your code ran out of time. Look for a loop that never ends, or for work that grows too fast with the input.',
    memory_limit: 'Your code used more memory than the limit.',
    output_limit: 'Your code returned more data than can be checked.',
    deadlock: 'Every task is waiting, and nothing is left that could wake one up.',
    crashed: 'The Python process ended before it answered.',
  }[r.status];
  if (why) detail.push(h('p', {}, why));
  if (!detail.length) detail.push(h('p', { cls: 'muted' }, r.hidden ? 'Hidden case: inputs are not shown.' : 'No details.'));
  return h('details', { cls: 'case', open },
    h('summary', {}, h('span', { cls: 'grow' }, r.name, r.hidden ? h('span', { cls: 'muted' }, '  hidden') : null), verdict(r.status), h('span', { cls: 'muted' }, `${r.ms} ms`)),
    h('div', {}, detail));
}

// --- library ---------------------------------------------------------------------------------

let poll;

function sessionCard(state, refresh) {
  const { session: s, agent, prompt, inbox, inbox_path: inboxPath } = state;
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
    content.push(h('h1', {}, `${s.detail} is preparing your exercise`), h('p', { cls: 'muted', role: 'status' }, 'It reads your history and repositories, then writes and validates an exercise. This can take several minutes. You can keep practising meanwhile.'),
      h('button', { onclick: act('/session/cancel') }, 'Cancel'));
  } else if (status === 'waiting') {
    content.push(h('h1', {}, 'Waiting for a coding agent'), h('p', {}, 'Give this to any coding agent on this computer. The exercise appears here when it is published.'),
      h('pre', {}, prompt), h('div', { cls: 'row' },
        h('button', { cls: 'primary', onclick: (e) => navigator.clipboard.writeText(prompt).then(() => { e.target.textContent = 'Copied'; }) }, 'Copy prompt'),
        h('button', { onclick: act('/session/cancel') }, 'Cancel'),
        h('span', { cls: 'muted' }, 'To start one from here, see integrations/ in the README.')));
  } else if (status === 'ready') {
    content.push(h('h1', {}, 'Your exercise is ready'), s.reason ? h('p', {}, s.reason) : null,
      h('div', { cls: 'row' }, h('button', { cls: 'primary', onclick: () => { location.hash = `#/e/${s.exercise_id}`; } }, 'Open exercise'), h('button', { onclick: act('/session') }, 'Start another session')));
  } else {
    content.push(h('h1', {}, 'What should you practise next?'), h('p', { cls: 'muted' }, agent
      ? `${agent} looks at your history and repositories and picks for you.` : 'Your coding agent looks at your history and repositories and picks for you.'), start);
    if (status === 'failed') content.push(h('p', {}, 'The last session did not produce an exercise.'), h('pre', { cls: 'error-text' }, s.detail));
  }
  if (inbox.length) {
    content.push(h('div', { cls: 'row', style: 'margin-top:14px' }, h('span', { cls: 'grow' }, `${inbox.length} file${inbox.length > 1 ? 's' : ''} in `, h('code', {}, inboxPath)), h('button', { onclick: act('/inbox') }, 'Validate and import')),
      h('p', { cls: 'error-text', id: 'inbox-problem', role: 'alert' }));
  }
  return h('section', { cls: 'card session', 'aria-live': 'polite' }, content, problem);
}

async function library() {
  const filter = { difficulty: '', status: '' };
  const page = h('div', { cls: 'page' });
  view.replaceChildren(page);

  async function refresh() {
    const [state, exercises, repos] = await Promise.all([api('/session'), api('/exercises'), api('/repos')]);
    if (!page.isConnected) return;
    const rows = h('tbody');
    const fill = () => {
      const shown = exercises.filter((e) => (!filter.difficulty || e.difficulty === filter.difficulty) && (!filter.status || e.status === filter.status)).reverse();
      rows.replaceChildren(...shown.map((e) => {
        const [mark, colour, label] = SOLVED[e.status];
        return h('tr', {}, h('td', { cls: colour, title: label, 'aria-label': label }, mark), h('td', {}, h('a', { href: `#/e/${e.id}` }, e.title)),
          h('td', {}, e.concepts.map((c) => h('span', { cls: 'tag' }, c))), h('td', { cls: 'muted nowrap' }, e.repo), h('td', { cls: e.difficulty }, e.difficulty));
      }));
      if (!shown.length) rows.append(h('tr', {}, h('td', { colspan: 5, cls: 'muted' }, exercises.length ? 'No exercise matches these filters.' : 'No exercises yet. Start a practice session to get the first one.')));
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
    page.replaceChildren(
      sessionCard(state, refresh),
      h('div', { cls: 'row filters' }, h('h2', {}, 'Exercises'),
        choose('difficulty', 'Any difficulty', [['easy', 'Easy'], ['medium', 'Medium'], ['hard', 'Hard']]),
        choose('status', 'Any status', Object.entries(SOLVED).map(([k, v]) => [k, v[2]]))),
      h('table', {}, h('thead', {}, h('tr', {}, h('th', { 'aria-label': 'Status' }), ['Title', 'Concepts', 'Repository', 'Difficulty'].map((t) => h('th', {}, t)))), rows),
      h('h2', {}, 'Repositories'),
      h('div', { cls: 'card' },
        repos.map((r) => h('div', { cls: 'row' }, h('strong', {}, r.name), h('span', { cls: 'mono muted grow' }, r.path),
          r.problem ? h('span', { cls: 'bad' }, r.problem) : h('span', { cls: 'muted' }, r.concepts ? `${r.concepts} concepts${r.commits_since_analysis ? `, ${r.commits_since_analysis} commits behind` : ''}` : 'not analysed yet'))),
        h('form', { cls: 'row', onsubmit: connect, style: repos.length ? 'margin-top:12px' : '' }, path, h('button', {}, 'Connect')), problem));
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

// --- progress --------------------------------------------------------------------------------

async function progress() {
  const { concepts, history } = await api('/progress');
  view.replaceChildren(h('div', { cls: 'page' },
    h('h1', {}, 'Progress'),
    h('p', { cls: 'muted' }, 'What your submissions show, in the order your agent sees it. Passing tests is evidence of practice, not proof of production correctness.'),
    h('table', {}, h('thead', {}, h('tr', {}, ['Concept', 'Evidence', 'Why it ranks here', 'Submissions', 'Hints', 'Time'].map((t) => h('th', {}, t)))),
      h('tbody', {}, concepts.length ? concepts.map((c) => h('tr', {},
        h('td', {}, h('strong', {}, c.name), h('div', { cls: 'muted' }, c.repo)), h('td', { cls: `nowrap ${EVIDENCE[c.status]}` }, words(c.status)),
        h('td', {}, c.why, c.facts.cases_failed_repeatedly.length ? h('div', { cls: 'muted' }, `Failed more than once: ${c.facts.cases_failed_repeatedly.join('; ')}`) : null),
        h('td', { cls: 'nowrap' }, c.facts.submissions ? `${c.facts.submissions - c.facts.failed_submissions} of ${c.facts.submissions} accepted` : 'none'),
        h('td', {}, String(c.facts.hints_used)), h('td', { cls: 'nowrap' }, `${c.facts.minutes_spent} min`)))
        : h('tr', {}, h('td', { colspan: 6, cls: 'muted' }, 'Concepts appear once an agent has analysed a repository.')))),
    h('h2', {}, 'History'),
    h('table', {}, h('thead', {}, h('tr', {}, ['When', 'Exercise', 'Action', 'Result', 'Passed', 'Time'].map((t) => h('th', {}, t)))),
      h('tbody', {}, history.length ? history.map((a) => h('tr', {}, h('td', { cls: 'nowrap muted' }, a.at), h('td', {}, h('a', { href: `#/e/${a.exercise}` }, a.exercise)), h('td', {}, a.kind),
        h('td', { cls: 'nowrap' }, verdict(a.status)), h('td', { cls: 'nowrap' }, a.total ? `${a.passed} / ${a.total}` : ''), h('td', { cls: 'nowrap' }, `${a.minutes} min`)))
        : h('tr', {}, h('td', { colspan: 6, cls: 'muted' }, 'Nothing yet.')))))); 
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

async function solve(id) {
  let ex = await api(`/exercises/${id}`);
  await monacoReady;
  setTheme();
  const draft = `draft:${id}`;
  const timer = `time:${id}`;
  const models = { 'solution.py': monaco.editor.createModel(localStorage.getItem(draft) ?? ex.starter_code, 'python') };
  if (ex.support_code) models['support.py'] = monaco.editor.createModel(ex.support_code, 'python');
  models['solution.py'].onDidChangeContent(() => localStorage.setItem(draft, models['solution.py'].getValue()));

  // --- statement side
  const source = (s) => h('li', {}, h('code', {}, s.file), ' ', h('code', {}, s.symbol), s.note ? h('div', { cls: 'muted' }, s.note) : null);
  const left = tabs({
    Description: () => {
      const [, colour, label] = SOLVED[ex.status];
      return [h('h1', {}, ex.title), h('p', {}, h('span', { cls: ex.difficulty }, ex.difficulty), ' ', ex.status !== 'new' ? h('span', { cls: `tag ${colour}` }, label) : null, ex.concurrent ? h('span', { cls: 'tag' }, 'concurrent') : null),
        markdown(ex.statement), h('h3', {}, 'Examples'),
        ex.examples.map((c, i) => h('div', {}, h('p', {}, h('strong', {}, `${i + 1}. `), c.name), caseBody(ex, c), c.explanation ? h('p', { cls: 'muted' }, c.explanation) : null)),
        h('h3', {}, 'Constraints'), h('ul', {}, ex.constraints.map((c) => h('li', {}, markdownInline(c))), h('li', {}, `${ex.time_limit_s || 2} s CPU and ${ex.memory_mb || 256} MB per case`)),
        ex.support_code ? h('p', { cls: 'muted' }, 'Provided code is in the support.py tab. Import from it with ', h('code', {}, 'from support import ...')) : null];
    },
    Hints: () => [h('p', { cls: 'muted' }, 'Hints are recorded. A solve within a day of using one does not count as unaided.'),
      h('ol', {}, ex.hints.map((t) => h('li', {}, markdown(t)))),
      ex.hints.length < ex.hint_count ? h('button', { onclick: async () => { ex.hints = (await api(`/exercises/${id}/hint`, {})).hints; left.show('Hints'); } }, `Show hint ${ex.hints.length + 1} of ${ex.hint_count}`) : h('p', { cls: 'muted' }, 'No more hints.')],
    Attempts: async () => {
      const past = await api(`/exercises/${id}/attempts`);
      return past.length ? past.map((a) => h('details', { cls: 'case' },
        h('summary', {}, h('span', { cls: 'grow' }, verdict(a.status), ` ${a.kind}`), a.result && a.result.total ? h('span', {}, `${a.result.passed} / ${a.result.total}`) : null, h('span', { cls: 'muted' }, when(a.created))),
        h('div', {}, h('pre', {}, a.code), h('button', { onclick: () => { models['solution.py'].setValue(a.code); editor.focus(); } }, 'Load into editor')))) : h('p', { cls: 'muted' }, 'No attempts yet.');
    },
    Solution: async () => {
      if (!ex.solution_open) {
        return [h('p', {}, 'Opens when you solve the exercise. You can also open it now; that is recorded, and a solve within a day will not count as unaided.'),
          h('button', { onclick: async () => { await api(`/exercises/${id}/solution`, {}); ex.solution_open = true; left.show('Solution'); } }, 'Give up and show the solution')];
      }
      const s = await api(`/exercises/${id}/solution`, {});
      return [markdown(s.explanation), h('h3', {}, 'Reference solution'), h('pre', {}, s.code)];
    },
    Source: async () => {
      const from = ex.solution_open ? (await api(`/exercises/${id}/solution`, {})).provenance : ex.provenance;
      return [h('h3', {}, 'You practise'), h('ul', {}, ex.learning_objectives.map((o) => h('li', {}, o))), h('p', {}, ex.concepts.map((c) => h('span', { cls: 'tag' }, c))),
        h('h3', {}, 'Where it comes from'), h('p', {}, h('strong', {}, from.repo), ' at ', h('code', {}, from.commit.slice(0, 10))), h('ul', {}, from.sources.map(source)),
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
    h('button', { onclick: () => { if (confirm('Replace your code with the starter code?')) models['solution.py'].setValue(ex.starter_code); } }, 'Reset'), time);
  const results = h('div', { cls: 'body', 'aria-live': 'polite' }, h('p', { cls: 'muted' }, 'Run checks the examples. Submit also checks ', String(ex.hidden_count), ' hidden cases.'));
  const right = h('div', { cls: 'right' });
  right.append(h('section', { cls: 'pane', 'aria-label': 'Editor' }, editorTabs, host), gutter('rowwise', right, '--bottom'),
    h('section', { cls: 'pane', 'aria-label': 'Results' }, h('div', { cls: 'tabs' }, h('button', { 'aria-selected': true }, 'Results')), results));
  const page = h('div', { cls: 'solve' });
  page.append(h('section', { cls: 'pane', 'aria-label': 'Problem' }, left.bar, left.body), gutter('col', page, '--left'), right);
  view.replaceChildren(page);

  const editor = monaco.editor.create(host, { automaticLayout: true, minimap: { enabled: false }, fontSize: 13, scrollBeyondLastLine: false, tabSize: 4, padding: { top: 10 }, fixedOverflowWidgets: true, acceptSuggestionOnEnter: 'off' });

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
    results.replaceChildren(h('p', { cls: 'muted' }, kind === 'run' ? 'Running the examples…' : 'Checking all cases…'));
    monaco.editor.setModelMarkers(models['solution.py'], 'run', []);
    try {
      const r = await api(`/exercises/${id}/${kind}`, { code: models['solution.py'].getValue(), elapsed_s: seconds });
      const firstBad = r.cases.findIndex((c) => c.status !== 'pass');
      results.replaceChildren(
        h('p', {}, kind === 'run' && r.status === 'accepted' ? h('span', { cls: 'verdict good' }, 'Examples passed') : verdict(r.status, 'verdict'), h('span', { cls: 'muted' }, `   ${r.passed} of ${r.total} cases passed`)),
        ...(kind === 'submit' && r.status === 'accepted' ? [h('p', { cls: 'muted' }, 'All cases passed. The solution and how your repository does it are in the Solution tab.')] : []),
        ...[...r.cases].sort((a, b) => (a.status === 'pass') - (b.status === 'pass')).map((c) => resultCase(ex, c, c === r.cases[firstBad])));
      const error = (r.cases[firstBad] || {}).error;
      if (error && error.line) monaco.editor.setModelMarkers(models['solution.py'], 'run', [{ severity: 8, message: `${error.types[0] || 'Exception'}: ${error.message}`, startLineNumber: error.line, endLineNumber: error.line, startColumn: 1, endColumn: 200 }]);
      if (kind === 'submit') {
        ex = await api(`/exercises/${id}`);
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

async function route() {
  const mine = ++visit;
  clearTimeout(poll);
  if (leave) leave();
  leave = undefined;
  actions.replaceChildren();
  const hash = location.hash || '#/';
  for (const a of document.querySelectorAll('header nav a')) a.toggleAttribute('aria-current', a.getAttribute('href') === hash);
  const exercise = hash.match(/^#\/e\/([a-z0-9-]+)$/);
  try {
    const done = await (exercise ? solve(exercise[1]) : hash === '#/progress' ? progress() : library());
    if (mine === visit) leave = done; else if (done) done();
  } catch (e) {
    view.replaceChildren(h('div', { cls: 'page' }, h('h1', {}, 'This page could not load'), h('p', { cls: 'error-text' }, e.message), h('a', { href: '#/' }, 'Back to exercises')));
  }
}

addEventListener('hashchange', route);
route();
