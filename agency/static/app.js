// Client portal and admin panel. The page asks the server for news every 2 seconds and redraws when something changed.
import { h, api, tag, tone, when, plural, markdown, planCard } from './common.js';
import { calendar, reportView, stars, dayOf } from './views.js';
import { officePages } from './office.js';
import { secondStep } from './secure.js';

const ADMIN = location.pathname === '/admin';
const main = document.getElementById('main'), side = document.getElementById('side'), toast = document.getElementById('toast');
const DESKS = { client: 'Client Manager', social: 'Social Media Manager' };
const TASK = { new: [ADMIN ? 'Queued' : 'Received', ''], running: ['In progress', 'work'], review: [ADMIN ? 'To approve' : 'Being checked', 'warn'], blocked: ['Blocked', 'bad'], done: [ADMIN ? 'Completed' : 'Done', 'ok'] };
const PROPOSAL = { Sent: ['Waiting for you', 'warn'], Accepted: ['Accepted', 'ok'], Rejected: ['Declined', ''] };
const POST = { draft: ['Waiting for approval', 'warn'], approved: ['Approved', 'ok'], rejected: ['Rejected', ''], published: ['Published', 'ok'] };
const label = ([text, kind]) => tag(text, kind);
const drafts = {};  // text typed into fields, kept while the page redraws
let data, shown = '', desk = 'client';

const route = () => location.hash.slice(1).split('/');

function field(tagName, key, props = {}, ...children) {
  const el = h(tagName, { ...props, 'data-key': key, oninput: e => { drafts[key] = e.target.value; props.oninput?.(e); } }, ...children);
  if (drafts[key] !== undefined) el.value = drafts[key];
  return el;
}

function fail(error) {
  if (error.status === 401) { location.href = '/login?again'; return; }
  tell(error.message);
}

function tell(text, good = false) {
  toast.textContent = text;
  toast.classList.toggle('good', good);
  toast.hidden = false;
  clearTimeout(tell.timer);
  tell.timer = setTimeout(() => { toast.hidden = true; }, 6000);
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
  h('thead', {}, h('tr', {}, ['Task ID', 'Timestamp', 'Assigned By', 'Agent Name', 'Task Description', 'Priority', 'Status', 'Result', 'Completion Time'].map(c => h('th', {}, c)))),
  h('tbody', {}, rows.map(r => h('tr', {}, h('td.time', {}, r.ref), h('td.time', {}, r.time), h('td', {}, r.assigned_by), h('td', {}, r.agent), h('td.wide', {}, r.task), h('td', {}, r.priority), h('td', {}, tag(r.status, tone(r.status))),
    h('td', {}, r.link ? h('a', { href: r.link }, 'Open') : ''), h('td.time', {}, r.finished)))))) :
  h('p.panel.empty', {}, 'Nothing here yet. A row appears with every new task.');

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
      markdown(task.result), h('div.row.noprint', {}, h('button.button.quiet', { type: 'button', onclick: () => save(task) }, 'Download'),
        h('button.button.quiet', { type: 'button', onclick: () => print() }, 'Print or save as PDF')), rating(task))];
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
  proposals: ['Proposals', () => [h('h1', {}, 'Proposals'), data.proposals.length ? data.proposals.map(p => h('article.panel.pad.stack', {},
    h('div.row.between', {}, h('h2', {}, p.title), label(PROPOSAL[p.status])),
    h('p.soft', {}, `${data.plans.find(x => x.id === p.plan).name} plan, ${data.currency}${p.price} a month. ${when(p.updated)}`), markdown(p.content),
    p.status === 'Sent' ? h('div.row', {}, button('Accept', 'proposal', { id: p.id, accept: true }), button('Decline', 'proposal', { id: p.id, accept: false }, '.quiet')) : null))
    : h('p.panel.empty', {}, 'No proposals yet. Ask your client manager if you need something bigger.')],
    () => data.proposals.filter(p => p.status === 'Sent').length],
  plan: ['Plan', () => [h('h1', {}, 'Plan'), h('p', {}, 'The change works at once. This is a student project, so no payment is taken.'),
    h('div.plans', {}, data.plans.map(p => {
      const current = p.id === data.client.plan;
      const card = planCard(p, data.currency, false, current ? h('p', {}, h('strong', {}, 'Your current plan')) : button('Switch to ' + p.name, 'plan', { plan: p.id }, '.quiet'));
      if (current) card.classList.add('current');
      return card;
    }))]],
  account: ['Account', accountPage],
};

function save(task) {
  const url = URL.createObjectURL(new Blob([`# ${task.title}\n\n${task.result}\n`], { type: 'text/markdown' }));
  h('a', { href: url, download: task.title.replace(/[^\w -]+/g, '').trim().slice(0, 60) + '.md' }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function accountPage() {
  const c = data.client, now = { company: c.company, website: c.website, about: c.about, name: data.user.name, old: '', new: '' };
  for (const [k, v] of Object.entries(now)) drafts['my-' + k] ??= v;
  const typed = keys => Object.fromEntries(keys.map(k => [k, drafts['my-' + k]]));
  const line = (name, key, props) => h('label', {}, name, field('input', 'my-' + key, { required: true, maxlength: 200, ...props }));
  const submit = (path, keys, text) => async e => {
    e.preventDefault();
    if (!await act(path, typed(keys), e.submitter)) return;
    for (const k of keys) delete drafts['my-' + k];
    draw(true);
    tell(text, true);
  };
  return [h('h1', {}, 'Account'),
    h('form.panel.pad.form', { onsubmit: submit('account', ['company', 'website', 'about', 'name'], 'Saved') }, h('h2', {}, 'Company'),
      h('div.two', {}, line('Company', 'company', { maxlength: 100 }), line('Website', 'website', { required: false })),
      h('label', {}, 'What you do', h('small', {}, 'The team reads this before every task'), field('textarea', 'my-about', { rows: 3, maxlength: 600 })),
      line('Your name', 'name', { maxlength: 100 }), h('div', {}, h('button.button', {}, 'Save'))),
    h('label.panel.pad.switch', {}, h('input', { type: 'checkbox', checked: c.notify === 1, onchange: e => act('notify', { on: e.target.checked }) }),
      h('span', {}, 'Email me when work is ready', h('small', {}, 'To ' + data.user.email))),
    h('form.panel.pad.form', { onsubmit: submit('password', ['old', 'new'], 'The password is changed') }, h('h2', {}, 'Password'),
      h('div.two', {}, line('Current password', 'old', { type: 'password', autocomplete: 'current-password' }), line('New password', 'new', { type: 'password', minlength: 8, autocomplete: 'new-password' })),
      h('div', {}, h('button.button.quiet', {}, 'Change password'))),
    secondStep(ui, data.user),
    h('section.panel.pad.stack', {}, h('h2', {}, 'Your data'), h('p', {}, 'See ', h('a', { href: '/privacy' }, 'how we use your data'), '. You can take a copy of everything we keep about you, or delete it.'),
      h('div', {}, h('a.button.quiet', { href: '/api/my-data', download: '' }, 'Download my data')),
      h('details', { 'data-open': 'forget' }, h('summary', {}, 'Delete my account'), h('form.form', { onsubmit: async e => {
        e.preventDefault();
        if (confirm('Delete your account, chats, tasks, posts and proposals? This cannot be undone.') && await remove(e.target.elements, e.submitter)) location.href = '/';
      } }, h('p', {}, 'Everything goes at once: account, chats, tasks, posts, reports and proposals. Encrypted backups keep a copy for up to 14 days.'),
      h('label', {}, 'Password', field('input', 'forget-password', { name: 'password', type: 'password', autocomplete: 'current-password', required: true })),
      data.user.mfa_on ? h('label', {}, 'Code from the app', field('input', 'forget-code', { name: 'code', autocomplete: 'one-time-code', maxlength: 20, required: true })) : null,
      h('div', {}, h('button.button', {}, 'Delete everything')))))];
}

async function remove(form, button) {
  button.disabled = true;
  try {
    await api('forget-me', { password: form.password.value, code: form.code?.value });
    return true;
  } catch (e) {
    fail(e);
    button.disabled = false;
    return false;
  }
}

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
      h('div.pad.row.between', {}, h('div', {}, h('h2', {}, c.company), h('p.small.soft', {}, `${c.contact || 'No account yet'}, ${c.plan_name} plan`)),
        c.ai_paused ? button('Give the chat back to AI', 'admin/pause', { client: c.id, paused: false }) : button('Take over the chat', 'admin/pause', { client: c.id, paused: true }, '.quiet')),
      chatLog(c.chats[kind], 'admin', c.typing.includes(kind), DESKS[kind]),
      composer(`admin-${kind}-${c.id}`, c.ai_paused ? 'Write to the client' : 'Write to the client. The AI will step back', text => act('admin/send', { client: c.id, desk: kind, text }))))];
}

let editing = 0;
const filters = { agent: '', status: '', priority: '', since: '' };

function taskPage(task) {
  const note = field('textarea', 'note-' + task.id, { rows: 2, maxlength: 1000, 'aria-label': 'What to change', placeholder: 'What should be changed?' });
  if (drafts['note-' + task.id] === undefined && task.status === 'review' && task.check_status === 'Needs review') note.value = task.check_note;
  const step = (text, action, kind) => button(text, 'admin/task-action', { id: task.id, action }, kind);
  const withNote = action => async e => { if (await act('admin/task-action', { id: task.id, action, note: note.value }, e.submitter || e.currentTarget)) delete drafts['note-' + task.id]; };
  const stop = () => { editing = 0; delete drafts.result; draw(true); };
  const about = [['Task ID', `${data.prefix}-${task.id}`], ['For', task.company], ['Employee', task.agent_title], ['Assigned by', task.assigned_by], ['Priority', task.priority], ['Deadline', task.deadline || 'None'], ...(task.after ? [['Needs', h('a', { href: '#tasks/' + task.after }, `the result of ${data.prefix}-${task.after}`)]] : []),
    ['Created', when(task.created)], ['Started', task.started ? when(task.started) : 'Not yet'], ['Completed', task.finished ? when(task.finished) : 'Not yet']];
  return [h('p', {}, h('a', { href: '#tasks' }, 'Back to all tasks')), h('article.panel.pad.stack', {},
    h('div.row.between', {}, h('h1', {}, task.title), label(TASK[task.status])),
    h('dl', {}, about.map(([a, b]) => [h('dt', {}, a), h('dd', {}, b)])), h('p', {}, task.brief),
    task.status === 'new' ? h('div.row', {}, task.go ? h('p.soft', {}, 'In the queue. It starts when an employee is free.') : step('Start work', 'run'), step('Cancel task', 'cancel', '.quiet')) : null,
    task.status === 'running' ? h('p.typing', {}, `${task.agent_title} is working, then the Project Manager checks the result. This takes a minute or two`) : null,
    task.status === 'blocked' ? h('form.form', { onsubmit: e => { e.preventDefault(); withNote('unblock')(e); } }, h('p.error', {}, task.check_note || 'Blocked'), note,
      h('div.row', {}, h('button.button', {}, 'Answer and start again'), step('Start again as it is', 'run', '.quiet'), step('Cancel task', 'cancel', '.quiet'))) : null,
    task.status === 'review' ? h('section.stack', {}, h('div.row', {}, tag('Project Manager: ' + task.check_status, tone(task.check_status)), h('span', {}, task.check_note)),
      h('div.row', {}, step(task.client_id ? 'Approve and send to client' : 'Approve', 'approve'),
        h('button.button.quiet', { type: 'button', onclick: () => { editing = task.id; drafts.result = task.result; draw(true); } }, 'Edit the result')),
      h('form.form', { onsubmit: e => { e.preventDefault(); withNote('return')(e); } }, note, h('div.row', {}, h('button.button.quiet', {}, 'Send back to the employee'),
        h('button.button.quiet', { type: 'button', onclick: withNote('block') }, 'Mark as blocked')))) : null),
  editing === task.id && task.status === 'review' ? h('form.panel.pad.form', { onsubmit: async e => { e.preventDefault(); if (await act('admin/task-action', { id: task.id, action: 'edit', result: drafts.result }, e.submitter)) stop(); } },
    field('textarea', 'result', { rows: 18, maxlength: 20000, 'aria-label': 'Result', required: true }),
    h('div.row', {}, h('button.button', {}, 'Save'), h('button.button.quiet', { type: 'button', onclick: stop }, 'Cancel')))
    : task.result ? h('section.panel.pad', {}, markdown(task.result)) : null,
  task.rating ? h('section.panel.pad.stack', {}, h('h2', {}, 'Rating from the client'), stars(task.rating), task.feedback ? h('p', {}, task.feedback) : null) : null];
}

const admin = {
  overview: ['Overview', () => {
    const count = s => data.tasks.filter(t => t.status === s);
    const todo = [...data.clients.filter(waits).map(c => [`${c.company} needs a person in the chat`, '#desk/' + c.id]),
      ...count('review').map(t => [`Approve: ${t.title}`, '#tasks/' + t.id]), ...count('blocked').map(t => [`Blocked: ${t.title}`, '#tasks/' + t.id]),
      ...count('new').filter(t => !t.go).map(t => [`Start: ${t.title}`, '#tasks/' + t.id]), ...data.posts.filter(p => p.status === 'approved').map(p => [`Publish the approved ${p.network} post for ${p.company}`, '#social']),
      ...data.sales.proposals.filter(p => p.status === 'Draft').map(p => [`Approve the proposal: ${p.title}`, '#sales/' + p.lead_id])];
    const number = (n, text) => h('div', {}, h('b', {}, n), text);
    return [h('h1', {}, 'Overview'),
      h('section.numbers', {}, number(data.clients.length, data.clients.length === 1 ? 'client' : 'clients'), number(data.currency + data.income, 'a month in plans, no real payments'),
        number(count('running').length, 'in progress'), number(count('blocked').length, 'blocked'), number(count('done').length, 'completed'), number(data.numbers.sales.leads_today.length, 'leads today'), number(`${data.ai_calls} of ${data.ai_limit}`, 'AI calls used today')),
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
    if (id === 'new') return newTask(route()[2]);
    const column = (title, statuses) => {
      const f = filters, list = data.tasks.filter(t => statuses.includes(t.status) && (!f.agent || t.agent === f.agent) && (!f.priority || t.priority === f.priority) && t.created.slice(0, 10) >= f.since);
      return h('section', {}, h('h2', {}, `${title} (${list.length})`), list.map(t => h('a.panel.card', { href: '#tasks/' + t.id }, h('strong', {}, t.title),
        h('span.small.soft', {}, `${data.prefix}-${t.id}, ${t.agent_title}, for ${t.company}`),
        h('span.row', {}, t.priority === 'Normal' ? null : tag(t.priority, t.priority === 'High' ? 'bad' : ''), t.deadline && t.status !== 'done' ? tag('By ' + t.deadline, t.deadline < dayOf(new Date()) ? 'bad' : '') : null,
          t.status === 'review' ? tag('Check: ' + t.check_status, tone(t.check_status)) : t.status === 'new' && !t.go ? tag('Not started', 'warn') : null),
        h('span.small.soft', {}, t.status === 'done' ? 'Completed ' + when(t.finished) : 'Created ' + when(t.created)))));
    };
    const choose = (name, key, list) => h('label.small', {}, name, h('select', { onchange: e => { filters[key] = e.target.value; draw(true); } }, [['', 'All'], ...list].map(([id, text]) => h('option', { value: id, selected: filters[key] === id }, text))));
    const all = [['new', 'Queued'], ['running', 'In progress'], ['review', 'To approve'], ['blocked', 'Blocked'], ['done', 'Completed']];
    return [h('div.row.between', {}, h('h1', {}, 'Tasks'), h('a.button', { href: '#tasks/new' }, 'New task')),
      h('div.filters', {}, choose('Employee', 'agent', data.team.map(a => [a.name, a.title])), choose('Status', 'status', all), choose('Priority', 'priority', data.priorities.map(p => [p, p])),
        h('label.small', {}, 'Created since', h('input', { type: 'date', value: filters.since, onchange: e => { filters.since = e.target.value; draw(true); } }))),
      h('div.kanban', {}, all.filter(([id]) => !filters.status || id === filters.status).map(([id, text]) => column(text, [id])))];
  }, () => data.tasks.filter(t => ['blocked', 'review'].includes(t.status) || (t.status === 'new' && !t.go)).length],
  clients: ['Clients', id => clientPage(data.clients.find(c => c.id === Number(id))) || [h('h1', {}, 'Clients'), h('div.panel.scroll', {}, h('table', {},
    h('thead', {}, h('tr', {}, ['Company', 'Contact', 'Plan', 'Tasks', 'Posts', 'Site score', 'Client since'].map(c => h('th', {}, c)))),
    h('tbody', {}, data.clients.map(c => h('tr', {}, h('td', {}, h('a', { href: '#clients/' + c.id }, h('strong', {}, c.company)), h('div.small.soft', {}, c.website || 'No website')),
      h('td', {}, c.contact || 'No account yet', h('div.small.soft', {}, c.email)), h('td', {}, `${c.plan_name}, ${data.currency}${c.price}`),
      h('td', {}, `${c.usage.tasks_used} of ${c.usage.tasks_limit}`), h('td', {}, c.usage.posts_limit ? `${c.usage.posts_used} of ${c.usage.posts_limit}` : 'Not included'), h('td', {}, c.scores.at(-1)?.score ?? 'No checks'), h('td.time', {}, c.created.slice(0, 10)))))))]],
  team: ['Team', () => [h('h1', {}, 'Team'), h('div.people', {}, data.team.map(a => {
    const n = data.numbers.team.find(x => x.name === a.name), doing = data.tasks.find(t => t.agent === a.name && t.status === 'running'), busy = a.busy || doing;
    const last = a.last?.task || data.tasks.find(t => t.agent === a.name)?.title;
    const small = (value, text) => h('div', {}, h('b', {}, value), text);
    return h('article.panel.pad.stack', {}, h('div.row.between', {}, h('h2', {}, a.title), busy ? tag('Working', 'work') : n.blocked ? tag('Blocked', 'bad') : tag('Free')), h('p.small.soft', {}, a.task),
      h('p', {}, doing ? ['Now: ', h('a', { href: '#tasks/' + doing.id }, doing.title)] : busy ? 'Now: answering a message' : last ? `Last: ${last}` : 'No tasks yet'),
      h('div.numbers.tight', {}, small(n.completed_today, 'done today'), small(n.completed_this_week, 'this week'), small(n.open, 'open')),
      a.rating.count ? h('span.row', {}, stars(a.rating.average), h('span.small', {}, `${a.rating.average} from ${plural(a.rating.count, 'rating')}`)) : null,
      h('div.row', {}, h('a.button.quiet', { href: '#team-chat/' + a.name }, 'Chat'), h('a.button.quiet', { href: '#tasks/new/' + a.name }, 'Give a task')));
  }))]],
  ledger: ['Ledger', () => [h('h1', {}, 'Ledger'), h('p', {}, 'One row for every task, updated when the status changes. The same rows go to the Google Sheet.'),
    h('div.row.between', {}, h('p.small.soft', {}, 'Google Sheet: ' + data.sheet), h('a.button.quiet', { href: '/api/admin/export/tasks.csv', download: '' }, 'Download CSV')), ledgerTable(data.ledger)]],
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

function newTask(who) {
  if (newTask.who !== who && data.team.some(a => a.name === who)) drafts['new-agent'] = who;
  newTask.who = who;
  const options = list => list.map(([id, text]) => h('option', { value: id }, text));
  const form = h('form.panel.pad.form', { onsubmit: async e => {
    e.preventDefault();
    const f = form.elements;
    const made = await act('admin/task', { client: Number(f.client.value), agent: f.agent.value, title: f.title.value, brief: f.brief.value,
      priority: f.priority.value, deadline: f.deadline.value, later: f.later.checked }, e.submitter);
    if (made) { for (const k of Object.keys(drafts)) if (k.startsWith('new-')) delete drafts[k]; location.hash = 'tasks/' + made.id; }
  } },
  h('div.two', {}, h('label', {}, 'Client', field('select', 'new-client', { name: 'client' }, options([[0, 'Our own agency'], ...data.clients.map(c => [c.id, c.company])]))),
    h('label', {}, 'Employee', field('select', 'new-agent', { name: 'agent' }, options([...data.team].reverse().map(a => [a.name, a.title]))))),
  h('label', {}, 'Task', field('input', 'new-title', { name: 'title', maxlength: 120, required: true })),
  h('label', {}, 'Brief', h('small', {}, 'Everything the employee needs to know'), field('textarea', 'new-brief', { name: 'brief', rows: 5, maxlength: 4000, required: true })),
  h('div.two', {}, h('label', {}, 'Priority', field('select', 'new-priority', { name: 'priority' }, data.priorities.map(p => h('option', { value: p, selected: p === 'Normal' }, p)))),
    h('label', {}, 'Deadline, if there is one', field('input', 'new-deadline', { type: 'date', name: 'deadline', min: dayOf(new Date()) }))),
  h('label.switch', {}, h('input', { type: 'checkbox', name: 'later' }), h('span', {}, 'Do not start yet')),
  h('div', {}, h('button.button', {}, 'Assign the task')));
  return [h('p', {}, h('a', { href: '#tasks' }, 'Back to all tasks')), h('h1', {}, 'New task'), form];
}

// Drawing

const ui = { data: () => data, act, button, field, drafts, draw, chatLog, composer };
const office = officePages(ui);
const pages = ADMIN ? { overview: admin.overview, 'team-chat': office['team-chat'], tasks: admin.tasks, team: admin.team, reports: office.reports, sales: office.sales,
  desk: admin.desk, social: admin.social, clients: admin.clients, users: office.users, security: office.security, ledger: admin.ledger, emails: admin.emails } : portal;

function draw(force) {
  const [wanted, id] = route(), page = pages[wanted] ? wanted : Object.keys(pages)[0];
  const state = JSON.stringify([page, id, desk, data]);
  if (!force && state === shown) return;
  const moved = !shown.startsWith(JSON.stringify([page, id, desk]).slice(0, -1) + ',');
  shown = state;
  const active = document.activeElement, key = active?.dataset?.key, selection = key && active.selectionStart != null ? [active.selectionStart, active.selectionEnd] : null;  // an email field has no cursor position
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
