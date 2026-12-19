// Client portal and admin panel. The page asks the server for news every 2 seconds and redraws when something changed.
import { h, api, tag, tone, when, plural, markdown, planCard } from './common.js';
import { calendar, reportView, stars, dayOf } from './views.js';

const ADMIN = location.pathname === '/admin';
const main = document.getElementById('main'), side = document.getElementById('side'), toast = document.getElementById('toast');
const DESKS = { client: 'Client Manager', social: 'Social Media Manager' };
const TASK = { new: ['Received', ''], running: ['In progress', 'work'], review: [ADMIN ? 'To approve' : 'Being checked', 'warn'], failed: ['Failed', 'bad'], done: ['Done', 'ok'] };
const POST = { draft: ['Waiting for approval', 'warn'], approved: ['Approved', 'ok'], rejected: ['Rejected', ''], published: ['Published', 'ok'] };
const label = ([text, kind]) => tag(text, kind);
const drafts = {};  // text typed into fields, kept while the page redraws
let data, shown = '', desk = 'client';

const route = () => location.hash.slice(1).split('/');

function field(tagName, key, props = {}, ...children) {
  const el = h(tagName, { ...props, 'data-key': key, oninput: e => { drafts[key] = e.target.value; } }, ...children);
  if (drafts[key] !== undefined) el.value = drafts[key];
  return el;
}

function fail(error) {
  if (error.status === 401) { location.href = '/login'; return; }
  toast.textContent = error.message;
  toast.hidden = false;
  clearTimeout(fail.timer);
  fail.timer = setTimeout(() => { toast.hidden = true; }, 6000);
}

async function act(path, body, button) {
  if (button) button.disabled = true;
  try {
    const answer = await api(path, body);
    await refresh();
    return answer || true;
  } catch (e) {
    fail(e);
    return null;
  } finally {
    if (button) button.disabled = false;
  }
}

const button = (text, path, body, kind = '') => h('button.button' + kind, { type: 'button', onclick: e => act(path, body, e.currentTarget) }, text);

// Parts used on both sides

function chatLog(messages, mine, busy, title) {
  return h('div.log', { 'data-scroll': 'chat', tabindex: 0, role: 'log', 'aria-label': 'Chat with the ' + title },
    messages.map(m => h('div.msg' + (m.sender === mine ? '.mine' : '') + (m.sender === 'admin' && mine !== 'admin' ? '.person' : '') + (m.sender === 'system' ? '.system' : ''), {},
      m.sender === 'system' ? null : h('div.who', {}, `${m.author}${m.sender === 'agent' ? ', AI' : m.sender === 'admin' ? ', person' : ''} · ${when(m.created)}`),
      h('div.text', {}, m.text))),
    busy ? h('p.typing.small', {}, `${title} is writing`) : null);
}

function composer(key, placeholder, send) {
  const input = field('textarea', key, { rows: 1, maxlength: 2000, placeholder, 'aria-label': placeholder });
  const submit = async () => {
    const text = input.value.trim();
    if (!text) return;
    drafts[key] = input.value = '';
    if (!await send(text)) { drafts[key] = text; draw(true); }
  };
  input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); } });
  return h('form.compose', { onsubmit: e => { e.preventDefault(); submit(); } }, input, h('button.button', {}, 'Send'));
}

function meter(name, used, limit) {
  const fill = h('i');
  fill.style.width = (limit ? Math.min(100, used / limit * 100) : 0) + '%';
  return h('div.meter', {}, h('div.row.between', {}, h('span', {}, name), h('span', {}, `${used} of ${limit}`)), h('div.bar', {}, fill));
}

const postCard = (p, buttons, company) => h('article.panel.post', { id: 'post-' + p.id, tabindex: -1 },
  h('div.row.between', {}, h('h2', {}, company ? `${p.network}, ${company}` : p.network), label(POST[p.status])),
  h('p.body', {}, p.text), h('p.small.soft', {}, 'Photo idea: ' + p.image),
  !ADMIN && ['draft', 'approved'].includes(p.status) ? h('label.small', {}, 'Day', h('input', { type: 'date', value: p.day, min: dayOf(new Date()), onchange: e => { if (e.target.value) act('post-day', { id: p.id, day: e.target.value }); } }))
    : h('p.small', {}, p.day ? 'Day: ' + new Date(p.day + 'T00:00').toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }) : 'No day yet'), buttons ? h('div.row', {}, buttons) : null);

// What still needs a decision or publishing comes first, then by day.
const byDay = posts => [...posts].sort((a, b) => (['published', 'rejected'].includes(a.status) - ['published', 'rejected'].includes(b.status)) || a.day.localeCompare(b.day));

function showPost(p) {
  const card = document.getElementById('post-' + p.id);
  card.scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'center' });
  card.focus({ preventScroll: true });
}

function rating(task) {
  const note = field('input', 'rate-' + task.id, { maxlength: 500, placeholder: 'What was good or bad? You can leave this empty', 'aria-label': 'Comment on this work' });
  if (drafts['rate-' + task.id] === undefined) note.value = task.feedback;
  return h('section.rate.stack', {}, h('h2', {}, task.rating ? 'Your rating' : 'How good is this work?'), note,
    h('div.row', {}, [1, 2, 3, 4, 5].map(n => h('button.star' + (n <= task.rating ? '.on' : ''), { type: 'button', 'aria-label': `${n} out of 5`, 'aria-pressed': String(n === task.rating), onclick: async e => {
      if (await act('rate', { id: task.id, rating: n, feedback: note.value }, e.currentTarget)) delete drafts['rate-' + task.id];
    } }, '★')), task.rating ? h('span.soft', {}, `${task.rating} out of 5, thank you`) : null));
}

const ledgerTable = rows => rows.length ? h('div.panel.scroll', {}, h('table', {},
  h('thead', {}, h('tr', {}, ['Timestamp', 'Agent Name', 'Task Performed', 'Output Status'].map(c => h('th', {}, c)))),
  h('tbody', {}, rows.map(r => h('tr', {}, h('td.time', {}, r.time), h('td', {}, r.agent), h('td', {}, r.task), h('td', {}, tag(r.status, tone(r.status)))))))) :
  h('p.panel.empty', {}, 'Nothing here yet. A row appears after every finished job.');

// Client portal

const portal = {
  chat: ['Chat', () => {
    const { usage } = data, hasSocial = usage.posts_limit > 0;
    const open = data.tasks.filter(t => t.status !== 'done');
    const locked = desk === 'social' && !hasSocial;
    return [h('h1', {}, 'Chat'), h('div.desk', {},
      h('section.panel.chat', {},
        h('div.tabs', {}, Object.entries(DESKS).map(([id, name]) => h('button', { type: 'button', 'aria-pressed': String(desk === id), onclick: () => { desk = id; draw(true); } }, name))),
        locked ? h('div.empty.stack', {}, h('p', {}, 'Your plan has no social media yet. Move to Midnight or Till Dawn to work with this manager.'), h('div', {}, h('a.button', { href: '#plan' }, 'See plans')))
          : [chatLog(data.chats[desk], 'client', data.typing.includes(desk), DESKS[desk]),
            composer('chat-' + desk, desk === 'client' ? 'Ask a question or request a task' : 'Say what you want to post about', text => act('send', { desk, text }))]),
      h('aside.stack', {},
        data.person ? h('p.panel.pad', {}, 'A person from the agency is in this chat now.') : null,
        h('section.panel.pad.stack', {}, h('h2', {}, 'This month'), meter('Tasks', usage.tasks_used, usage.tasks_limit), hasSocial ? meter('Posts', usage.posts_used, usage.posts_limit) : null),
        h('section.panel', {}, h('h2.pad', {}, 'In work'), open.length ? h('ul.list', {}, open.slice(0, 6).map(t => h('li.stack', {}, h('span', {}, t.title), h('span', {}, label(TASK[t.status]))))) : h('p.empty', {}, 'No open tasks. Ask for something in the chat.'))))];
  }],
  work: ['Work', id => {
    const task = data.tasks.find(t => t.id === Number(id) && t.status === 'done');
    if (task) return [h('p', {}, h('a', { href: '#work' }, 'Back to all work')), h('article.panel.pad.stack', {},
      h('div', {}, h('h1', {}, task.title), h('p.soft', {}, `${task.agent}, finished ${when(task.updated)}`)),
      task.check_note ? h('p', {}, task.check_note) : null, markdown(task.result), rating(task))];
    const group = (title, tasks, empty) => h('section.panel', {}, h('h2.pad', {}, title), tasks.length ? h('div.list', {}, tasks.map(t => {
      const inside = [h('span.row.between', {}, h('strong', {}, t.title), label(TASK[t.status])), h('span.soft.small', {}, `${t.agent}, ${when(t.updated)}`), t.rating ? stars(t.rating) : null];
      return t.status === 'done' ? h('a.item', { href: '#work/' + t.id }, inside) : h('div.stack', {}, inside);
    })) : h('p.empty', {}, empty));
    return [h('h1', {}, 'Work'),
      group('In work', data.tasks.filter(t => t.status !== 'done'), 'Nothing in work. Ask your client manager for a task.'),
      group('Completed', data.tasks.filter(t => t.status === 'done'), 'Finished work appears here after a person approves it.')];
  }],
  posts: ['Posts', () => [h('h1', {}, 'Posts'), data.posts.length ? calendar(data.posts, p => p.network, showPost, () => draw(true)) : null,
    data.posts.length ? h('div.posts', {}, byDay(data.posts).map(p => postCard(p, p.status === 'draft' ? [
      button('Approve', 'post', { id: p.id, decision: 'approve' }), button('Reject', 'post', { id: p.id, decision: 'reject' }, '.quiet')] : null)))
      : h('p.panel.empty', {}, 'No posts yet. Ask your social media manager for a draft.')],
    () => data.posts.filter(p => p.status === 'draft').length],
  report: ['Report', () => reportView({ ...data.client, tasks: data.tasks, posts: data.posts, scores: data.scores, summaries: data.summaries }, () => draw(true), () => null)],
  plan: ['Plan', () => [h('h1', {}, 'Plan'), h('label.panel.pad.switch', {}, h('input', { type: 'checkbox', checked: data.client.notify === 1, onchange: e => act('notify', { on: e.target.checked }) }),
    h('span', {}, 'Email me when work is ready', h('small', {}, 'To ' + data.user.email))), h('p', {}, 'The change works at once. This is a student project, so no payment is taken.'),
    h('div.plans', {}, data.plans.map(p => {
      const current = p.id === data.client.plan;
      const card = planCard(p, data.currency, false, current ? h('p', {}, h('strong', {}, 'Your current plan')) : button('Switch to ' + p.name, 'plan', { plan: p.id }, '.quiet'));
      if (current) card.classList.add('current');
      return card;
    }))]],
};

// Admin panel

const waits = c => c.needs_human || (c.ai_paused && Object.values(c.chats).some(chat => chat.at(-1)?.sender === 'client'));

function deskView(id, kind) {
  const people = data.clients.filter(c => c.chats[kind].length);
  const c = people.find(x => x.id === Number(id)) || people[0];
  const page = kind === 'client' ? 'desk' : 'social';
  if (!c) return [h('p.panel.empty', {}, 'No clients in this chat yet.')];
  return [h('div.desk.threads', {},
    h('nav.panel.list', { 'aria-label': 'Clients' }, people.map(x => h('a.item', { href: `#${page}/${x.id}`, 'aria-current': x === c ? 'true' : null },
      h('span.row.between', {}, h('strong', {}, x.company), waits(x) ? tag('Needs you', 'warn') : x.ai_paused ? tag('Person', 'work') : null),
      h('span.small.soft', {}, (x.chats[kind].at(-1).text.slice(0, 70)))))),
    h('section.panel.chat', {},
      h('div.pad.row.between', {}, h('div', {}, h('h2', {}, c.company), h('p.small.soft', {}, `${c.contact}, ${c.plan_name} plan`)),
        c.ai_paused ? button('Give the chat back to AI', 'admin/pause', { client: c.id, paused: false }) : button('Take over the chat', 'admin/pause', { client: c.id, paused: true }, '.quiet')),
      chatLog(c.chats[kind], 'admin', c.typing.includes(kind), DESKS[kind]),
      composer(`admin-${kind}-${c.id}`, c.ai_paused ? 'Write to the client' : 'Write to the client. The AI will step back', text => act('admin/send', { client: c.id, desk: kind, text }))))];
}

function taskPage(task) {
  const note = field('textarea', 'note-' + task.id, { rows: 2, maxlength: 1000, 'aria-label': 'What to change', placeholder: 'What should be changed?' });
  if (drafts['note-' + task.id] === undefined && task.check_status === 'Needs review') note.value = task.check_note;
  return [h('p', {}, h('a', { href: '#tasks' }, 'Back to all tasks')), h('article.panel.pad.stack', {},
    h('div.row.between', {}, h('h1', {}, task.title), label(TASK[task.status])),
    h('p.soft', {}, `${task.company}. ${task.agent_title}, updated ${when(task.updated)}`), h('p', {}, task.brief),
    task.status === 'new' || task.status === 'failed' ? h('div.row', {}, button('Start work', 'admin/task-action', { id: task.id, action: 'run' }), button('Cancel task', 'admin/task-action', { id: task.id, action: 'cancel' }, '.quiet')) : null,
    task.status === 'running' ? h('p.typing', {}, `${task.agent_title} is working, then the Project Manager checks the result. This takes a minute or two`) : null,
    task.status === 'failed' ? h('p.error', {}, task.check_note) : null,
    task.status === 'review' ? h('section.stack', {}, h('div.row', {}, tag('Project Manager: ' + task.check_status, tone(task.check_status)), h('span', {}, task.check_note)),
      h('div.row', {}, button('Approve and send to client', 'admin/task-action', { id: task.id, action: 'approve' })),
      h('form.form', { onsubmit: async e => { e.preventDefault(); if (await act('admin/task-action', { id: task.id, action: 'return', note: note.value }, e.submitter)) delete drafts['note-' + task.id]; } }, note, h('div', {}, h('button.button.quiet', {}, 'Send back to the employee')))) : null),
  task.result ? h('section.panel.pad', {}, markdown(task.result)) : null,
  task.rating ? h('section.panel.pad.stack', {}, h('h2', {}, 'Rating from the client'), stars(task.rating), task.feedback ? h('p', {}, task.feedback) : null) : null];
}

const admin = {
  overview: ['Overview', () => {
    const count = s => data.tasks.filter(t => t.status === s);
    const todo = [...data.clients.filter(waits).map(c => [`${c.company} needs a person in the chat`, '#desk/' + c.id]),
      ...count('review').map(t => [`Approve: ${t.title}`, '#tasks/' + t.id]), ...count('failed').map(t => [`Failed: ${t.title}`, '#tasks/' + t.id]),
      ...count('new').map(t => [`Start: ${t.title}`, '#tasks/' + t.id]), ...data.posts.filter(p => p.status === 'approved').map(p => [`Publish the approved ${p.network} post for ${p.company}`, '#social'])];
    const number = (n, text) => h('div', {}, h('b', {}, n), text);
    return [h('h1', {}, 'Overview'),
      h('section.numbers', {}, number(data.clients.length, data.clients.length === 1 ? 'client' : 'clients'), number(data.currency + data.income, 'a month in plans, no real payments'),
        number(count('done').length, 'tasks finished'), number(`${data.ai_calls} of ${data.ai_limit}`, 'AI calls used today')),
      h('section.panel', {}, h('h2.pad', {}, 'Waiting for you'), todo.length ? h('div.list', {}, todo.map(([text, href]) => h('a.item', { href }, text))) : h('p.empty', {}, 'Nothing is waiting. New requests and results will appear here.')),
      h('h2', {}, 'Latest work'), ledgerTable(data.ledger.slice(0, 6))];
  }],
  desk: ['Client desk', id => [h('h1', {}, 'Client desk'), ...deskView(id, 'client')], () => data.clients.filter(waits).length],
  social: ['Social desk', id => [h('h1', {}, 'Social desk'), ...deskView(id, 'social'), h('h2', {}, 'Posts'),
    data.posts.length ? calendar(data.posts, p => data.clients.length > 1 ? `${p.company}, ${p.network}` : p.network, showPost, () => draw(true)) : null,
    data.posts.length ? h('div.posts', {}, byDay(data.posts).map(p => postCard(p, p.status === 'approved' ? [button('Mark as published', 'admin/post', { id: p.id })] : null, p.company)))
      : h('p.panel.empty', {}, 'No posts yet. They appear when a client asks the Social Media Manager for drafts.')], () => data.posts.filter(p => p.status === 'approved').length],
  tasks: ['Tasks', id => {
    const task = data.tasks.find(t => t.id === Number(id));
    if (task) return taskPage(task);
    if (id === 'new') return newTask();
    const column = (title, statuses) => {
      const list = data.tasks.filter(t => statuses.includes(t.status));
      return h('section', {}, h('h2', {}, `${title} (${list.length})`), list.map(t => h('a.panel.card', { href: '#tasks/' + t.id }, h('strong', {}, t.title),
        h('span.small.soft', {}, `${t.company}, ${t.agent_title}`), t.status === 'failed' ? h('span', {}, label(TASK.failed)) : t.status === 'review' ? h('span', {}, tag('Check: ' + t.check_status, tone(t.check_status))) : null)));
    };
    return [h('div.row.between', {}, h('h1', {}, 'Tasks'), h('a.button', { href: '#tasks/new' }, 'New task')),
      h('div.kanban', {}, column('To start', ['new', 'failed']), column('In progress', ['running']), column('To approve', ['review']), column('Done', ['done']))];
  }, () => data.tasks.filter(t => ['new', 'failed', 'review'].includes(t.status)).length],
  clients: ['Clients', id => clientPage(data.clients.find(c => c.id === Number(id))) || [h('h1', {}, 'Clients'), h('div.panel.scroll', {}, h('table', {},
    h('thead', {}, h('tr', {}, ['Company', 'Contact', 'Plan', 'Tasks', 'Posts', 'Site score', 'Client since'].map(c => h('th', {}, c)))),
    h('tbody', {}, data.clients.map(c => h('tr', {}, h('td', {}, h('a', { href: '#clients/' + c.id }, h('strong', {}, c.company)), h('div.small.soft', {}, c.website || 'No website')),
      h('td', {}, c.contact, h('div.small.soft', {}, c.email)), h('td', {}, `${c.plan_name}, ${data.currency}${c.price}`),
      h('td', {}, `${c.usage.tasks_used} of ${c.usage.tasks_limit}`), h('td', {}, c.usage.posts_limit ? `${c.usage.posts_used} of ${c.usage.posts_limit}` : 'Not included'), h('td', {}, c.scores.at(-1)?.score ?? 'No checks'), h('td.time', {}, c.created.slice(0, 10)))))))]],
  team: ['Team', () => [h('h1', {}, 'Team'), h('ul.panel.list', {}, data.team.map(a => h('li.stack', {},
    h('div.row.between', {}, h('h2', {}, a.title), h('span.row', {}, a.rating.count ? [stars(a.rating.average), h('span.small', {}, `${a.rating.average} from ${plural(a.rating.count, 'rating')}`)] : null, a.busy ? tag('Working now', 'work') : tag('Free'))),
    h('p.small.soft', {}, a.last ? `Last: ${a.last.task}, ${when(a.last.time)}, ${a.last.status}` : 'No jobs from clients yet. Daily report: ' + a.task.toLowerCase()))))]],
  ledger: ['Ledger', () => [h('h1', {}, 'Ledger'), h('p', {}, 'Jobs done for clients in the portal. The same rows go to ledger.csv and, when it is connected, to the Google Sheet.'), ledgerTable(data.ledger)]],
  emails: ['Emails', () => [h('h1', {}, 'Emails'), h('p', {}, 'Clients get an email when work is ready, if they asked for it. You get one when a client signs up or needs a person. They leave through your Google script.'),
    data.mails.length ? h('div.panel.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, ['Time', 'To', 'Subject', 'Status'].map(c => h('th', {}, c)))),
      h('tbody', {}, data.mails.map(m => h('tr', {}, h('td.time', {}, m.created), h('td', {}, m.recipient === 'owner' ? 'You' : m.recipient), h('td', {}, m.subject), h('td', {}, tag(m.status, m.status === 'Sent' ? 'ok' : '')))))))
      : h('p.panel.empty', {}, 'No emails yet.')]],
};

function clientPage(c) {
  if (!c) return null;
  const summary = month => h('button.button', { type: 'button', onclick: async e => { e.currentTarget.textContent = 'Writing, about 20 seconds'; await act('admin/summary', { client: c.id, month }, e.currentTarget); draw(true); } }, c.summaries[month] ? 'Write the summary again' : 'Write the summary');
  return [h('p.row.noprint', {}, h('a', { href: '#clients' }, 'Back to all clients'), h('a', { href: '#desk/' + c.id }, 'Open the chat')),
    h('p.noprint', {}, c.about), ...reportView({ ...c, tasks: data.tasks.filter(t => t.client_id === c.id), posts: data.posts.filter(p => p.client_id === c.id) }, () => draw(true), summary)];
}

function newTask() {
  const options = list => list.map(([id, text]) => h('option', { value: id }, text));
  const form = h('form.panel.pad.form', { onsubmit: async e => {
    e.preventDefault();
    const f = form.elements;
    const made = await act('admin/task', { client: Number(f.client.value), agent: f.agent.value, title: f.title.value, brief: f.brief.value }, e.submitter);
    if (made) { for (const k of Object.keys(drafts)) if (k.startsWith('new-')) delete drafts[k]; location.hash = 'tasks/' + made.id; }
  } },
  h('div.two', {}, h('label', {}, 'Client', field('select', 'new-client', { name: 'client' }, options(data.clients.map(c => [c.id, c.company])))),
    h('label', {}, 'Employee', field('select', 'new-agent', { name: 'agent' }, options(data.workers.map(w => [w, data.team.find(a => a.name === w).title]))))),
  h('label', {}, 'Task', field('input', 'new-title', { name: 'title', maxlength: 120, required: true })),
  h('label', {}, 'Brief', h('small', {}, 'Everything the employee needs to know'), field('textarea', 'new-brief', { name: 'brief', rows: 5, maxlength: 4000, required: true })),
  h('div', {}, h('button.button', {}, 'Create task')));
  return [h('p', {}, h('a', { href: '#tasks' }, 'Back to all tasks')), h('h1', {}, 'New task'), form];
}

// Drawing

const pages = ADMIN ? admin : portal;

function draw(force) {
  const [wanted, id] = route(), page = pages[wanted] ? wanted : Object.keys(pages)[0];
  const state = JSON.stringify([page, id, desk, data]);
  if (!force && state === shown) return;
  const moved = !shown.startsWith(JSON.stringify([page, id, desk]).slice(0, -1) + ',');
  shown = state;
  const active = document.activeElement, key = active?.dataset?.key, selection = key && 'selectionStart' in active ? [active.selectionStart, active.selectionEnd] : null;
  const old = main.querySelector('[data-scroll]'), gap = old ? old.scrollHeight - old.scrollTop - old.clientHeight : 0, top = old?.scrollTop;

  const opened = [...main.querySelectorAll('details[open]')].map(d => d.dataset.open);
  const [title, view] = pages[page];
  main.replaceChildren(...view(id).flat(2).filter(Boolean));
  side.replaceChildren(h('a.brand', { href: '/' }, 'Night Shift ', h('span', {}, 'SEO')),
    h('nav', { 'aria-label': 'Sections' }, Object.entries(pages).map(([name, [text, , badge]]) => {
      const n = badge ? badge() : 0;
      return h('a', { href: '#' + name, 'aria-current': name === page ? 'page' : null }, text, n ? h('span.count', {}, n) : null);
    })),
    h('div.me', {}, h('div', {}, ADMIN ? data.user.name : data.client.company), h('button', { type: 'button', onclick: async () => { await api('logout', {}).catch(() => {}); location.href = '/'; } }, 'Sign out')));
  document.title = `${title}: Night Shift SEO`;

  for (const d of main.querySelectorAll('details')) d.open = !moved && opened.includes(d.dataset.open);
  const log = main.querySelector('[data-scroll]');
  if (log) log.scrollTop = moved || gap < 80 ? log.scrollHeight : top;  // stay put while reading old messages
  const again = key && main.querySelector(`[data-key="${CSS.escape(key)}"]`);
  if (again) { again.focus({ preventScroll: true }); if (selection) again.setSelectionRange(...selection); }
  if (moved) scrollTo(0, 0);
}

async function refresh() {
  data = await api(ADMIN ? 'admin' : 'portal');
  draw();
}

addEventListener('hashchange', () => draw());
async function loop() {
  try { if (!document.hidden || !data) await refresh(); } catch (e) { fail(e); }
  setTimeout(loop, 2000);
}
loop();
