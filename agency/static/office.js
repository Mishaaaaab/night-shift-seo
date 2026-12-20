// Pages of the admin panel: chat with the team, reports, sales and accounts.
import { h, tag, when, markdown } from './common.js';
import { dayOf, bars, columns } from './views.js';
import { secondStep, securityPage } from './secure.js';

const PROPOSAL = { Draft: 'warn', Approved: 'work', Sent: 'work', Accepted: 'ok', Rejected: 'bad' };
const STAGE = { New: '', Contacted: 'work', Qualified: 'work', 'Proposal Sent': 'warn', Won: 'ok', Lost: 'bad' };
const QUESTIONS = ['How many tasks are running right now?',
  'What is the status of the sales team? How many leads were generated today? Give me the details.',
  'How many posts were published today, and on which platforms?', 'Which tasks are blocked, and why?',
  'Which employee completed the most tasks this week?'];
const PERIODS = [[1, 'Today'], [7, 'Last 7 days'], [30, 'Last 30 days']];

export function officePages(ui) {
  const { act, button, field, drafts, draw } = ui;
  const D = () => ui.data();
  const go = hash => { location.hash = hash; };
  const clear = start => { for (const k of Object.keys(drafts)) if (k.startsWith(start)) delete drafts[k]; };
  const value = key => (drafts[key] || '').trim();
  const number = (n, text) => h('div', {}, h('b', {}, n), text);
  const options = (list, chosen) => list.map(([id, text]) => h('option', { value: id, selected: id === chosen }, text));
  const table = (heads, body, empty) => body.length
    ? h('div.panel.scroll', {}, h('table', {}, h('thead', {}, h('tr', {}, heads.map(c => h('th', {}, c)))), h('tbody', {}, body)))
    : h('p.panel.empty', {}, empty);
  const csv = (name, text) => h('a.button.quiet', { href: `/api/admin/export/${name}.csv`, download: '' }, text);
  const pdf = () => h('button.button.quiet', { type: 'button', onclick: () => print() }, 'Print or save as PDF');
  const line = (name, key, props = {}) => h('label', {}, name, field('input', key, { maxlength: 200, ...props }));
  const facts = list => h('dl', {}, list.map(([a, b]) => [h('dt', {}, a), h('dd', {}, b)]));
  const onsubmit = work => e => { e.preventDefault(); work(e.target.elements, e.submitter); };

  // Chat with the Project Manager and every employee

  function team(id) {
    const d = D(), person = d.team.find(a => a.name === id) || d.team.find(a => a.name === 'project-manager');
    const chat = d.boss[person.name], manager = person.name === 'project-manager';
    const send = text => act('admin/chat', { agent: person.name, text });
    const order = [...d.team].sort((a, b) => (b.name === 'project-manager') - (a.name === 'project-manager'));
    return [h('h1', {}, 'Team chat'), h('div.desk.threads', {},
      h('nav.panel.list', { 'aria-label': 'Employees' }, order.map(a => h('a.item', { href: '#team-chat/' + a.name, 'aria-current': a === person ? 'true' : null },
        h('span.row.between', {}, h('strong', {}, a.title), a.busy ? tag('Working', 'work') : null),
        h('span.small.soft', {}, (d.boss[a.name].at(-1)?.text || a.task).slice(0, 60))))),
      h('section.panel.chat', {},
        h('div.pad', {}, h('h2', {}, person.title),
          h('p.small.soft', {}, manager ? 'Knows every task, lead, post and proposal. Can give work to the others.' : 'Knows only its own tasks. Can take work from you.')),
        ui.chatLog(chat, 'admin', d.thinking.includes(person.name), person.title),
        manager && !chat.length ? h('div.pad.row', {}, QUESTIONS.map(q => h('button.button.quiet.ask', { type: 'button', onclick: () => send(q) }, q))) : null,
        ui.composer('team-' + person.name, manager ? 'Ask about the agency or assign a task' : 'Ask about the work or give a task', send)))];
  }

  // Reports of the agency

  let period = 7, agent = '';

  function reports() {
    const d = D(), days = [];
    for (let i = period - 1; i >= 0; i--) {
      const x = new Date();
      x.setDate(x.getDate() - i);
      days.push(dayOf(x));
    }
    const inside = t => Boolean(t) && t.slice(0, 10) >= days[0], time = t => new Date(t.replace(' ', 'T'));
    const mine = d.tasks.filter(t => !agent || t.agent === agent), done = mine.filter(t => t.status === 'done' && inside(t.finished));
    const rated = done.filter(t => t.rating), timed = done.filter(t => t.started && t.finished > t.started);
    const minutes = timed.length ? Math.round(timed.reduce((s, t) => s + (time(t.finished) - time(t.started)), 0) / timed.length / 60000) : null;
    const people = d.team.filter(a => !agent || a.name === agent);
    const count = (a, test) => d.tasks.filter(t => t.agent === a.name && test(t)).length;
    const finished = a => count(a, t => t.status === 'done' && inside(t.finished));
    const posts = d.posts.filter(p => p.status === 'published' && inside(p.updated)), leads = d.sales.leads.filter(l => inside(l.created));
    return [
      h('div.row.between', {},
        h('div', {}, h('h1', {}, 'Reports'), h('p.soft', {}, `${agent ? people[0].title : 'The whole agency'}, ${PERIODS.find(p => p[0] === period)[1].toLowerCase()}`)),
        h('div.row.noprint', {},
          h('select.auto', { 'aria-label': 'Period', onchange: e => { period = Number(e.target.value); draw(true); } }, options(PERIODS, period)),
          h('select.auto', { 'aria-label': 'Employee', onchange: e => { agent = e.target.value; draw(true); } }, options([['', 'All employees'], ...d.team.map(a => [a.name, a.title])], agent)),
          pdf(), csv('tasks', 'Tasks CSV'), csv('team', 'Team CSV'))),
      h('section.numbers', {}, number(done.length, 'completed'), number(mine.filter(t => t.status === 'running').length, 'in progress now'),
        number(mine.filter(t => t.status === 'blocked').length, 'blocked now'),
        number(minutes === null ? 'None' : minutes < 1 ? '< 1 min' : minutes < 120 ? minutes + ' min' : Math.round(minutes / 60) + ' h', 'from start to approval'),
        number(rated.length ? (rated.reduce((s, t) => s + t.rating, 0) / rated.length).toFixed(1) : 'None', 'average rating'),
        agent ? null : [number(leads.length, leads.length === 1 ? 'new lead' : 'new leads'), number(posts.length, posts.length === 1 ? 'post published' : 'posts published')]),
      h('div.two', {},
        h('section.panel.pad.stack', {}, h('h2', {}, 'Completed tasks by day'), columns(days.map(x => [x, done.filter(t => t.finished.startsWith(x)).length]))),
        h('section.panel.pad.stack', {}, h('h2', {}, 'Completed tasks by employee'), bars(people.map(a => [a.title, finished(a)])))),
      table(['Employee', 'Completed', 'Open', 'Blocked', 'Average rating'], people.map(a => h('tr', {}, h('td', {}, h('strong', {}, a.title)), h('td', {}, finished(a)),
        h('td', {}, count(a, t => ['new', 'running', 'review'].includes(t.status))), h('td', {}, count(a, t => t.status === 'blocked')), h('td', {}, a.rating.count ? a.rating.average : 'None'))), ''),
      h('section.panel.noprint', {}, h('div.row.between.pad', {}, h('h2', {}, 'Daily reports by email'), button('Send today’s report now', 'admin/report', {}, '.quiet')),
        d.reports.length ? h('div.list', {}, d.reports.map(r => h('details', { 'data-open': r.day }, h('summary', {}, r.subject), h('pre.letter', {}, r.text))))
          : h('p.empty', {}, 'No reports yet. The online version sends one every evening at 19:00.'))];
  }

  // Sales

  let query = '', source = '', form = '';
  const money = p => `${D().currency}${p.price} a month`;
  const planName = id => D().plans.find(x => x.id === id).name;

  function sales(id) {
    const d = D(), all = d.sales.leads, lead = all.find(l => l.id === Number(id));
    if (lead) return leadPage(lead);
    const today = dayOf(new Date()), won = d.sales.proposals.filter(p => p.status === 'Accepted');
    const sent = d.sales.proposals.filter(p => p.sent);
    const shown = all.filter(l => (!source || l.source === source) && `${l.company} ${l.name} ${l.email}`.toLowerCase().includes(query.toLowerCase()));
    const due = all.flatMap(l => l.followups.filter(f => !f.done).map(f => ({ ...f, lead: l }))).sort((a, b) => a.day.localeCompare(b.day));
    const toggle = (name, text, kind) => h('button.button' + kind, { type: 'button', onclick: () => { form = form === name ? '' : name; draw(true); } }, text);
    return [
      h('div.row.between', {}, h('h1', {}, 'Sales'), h('div.row.noprint', {}, toggle('add', 'Add a lead', ''), toggle('find', 'Find leads', '.quiet'),
        csv('leads', 'Leads CSV'), csv('proposals', 'Proposals CSV'), pdf())),
      form === 'add' ? addLead() : form === 'find' ? findLeads() : null,
      h('section.numbers', {}, number(all.filter(l => l.created.startsWith(today)).length, 'leads today'),
        number(all.filter(l => ['Qualified', 'Proposal Sent', 'Won'].includes(l.status)).length, 'qualified'), number(sent.length, 'proposals sent'), number(won.length, 'accepted'),
        number(sent.length ? Math.round(won.length / sent.length * 100) + '%' : 'None', 'conversion'), number(d.currency + won.reduce((s, p) => s + p.price, 0), 'a month from accepted, no real payments')),
      h('div.two', {},
        h('section.panel.pad.stack', {}, h('h2', {}, 'Leads by stage'), bars(d.sales.stages.map(s => [s, all.filter(l => l.status === s).length]))),
        h('section.panel', {}, h('h2.pad', {}, 'Follow-ups'), due.length ? h('div.list', {}, due.slice(0, 6).map(f => h('a.item', { href: '#sales/' + f.lead.id },
          h('span.row.between', {}, h('strong', {}, `${f.kind}: ${f.lead.company}`), tag(f.day, f.day <= today ? 'warn' : '')), h('span.small.soft', {}, f.note)))) : h('p.empty', {}, 'Nothing is planned.'))),
      h('div.row.noprint', {},
        h('input.auto', { type: 'search', 'data-key': 'lead-search', placeholder: 'Search by name or company', 'aria-label': 'Search leads', value: query, oninput: e => { query = e.target.value; draw(true); } }),
        h('select.auto', { 'aria-label': 'Source', onchange: e => { source = e.target.value; draw(true); } }, options([['', 'All sources'], ...[...new Set(all.map(l => l.source))].map(s => [s, s])], source))),
      h('div.kanban', {}, d.sales.stages.map(s => {
        const list = shown.filter(l => l.status === s);
        return h('section', {}, h('h2', {}, `${s} (${list.length})`), list.map(l => h('a.panel.card', { href: '#sales/' + l.id }, h('strong', {}, l.company), h('span.small.soft', {}, l.source),
          h('span.row', {}, l.busy ? tag('In work', 'work') : l.score === null ? null : tag('Score ' + l.score, l.score >= 60 ? 'ok' : '')))));
      })),
      h('h2', {}, 'All leads'), table(['Company', 'Contact', 'Source', 'Date', 'Score', 'Status'], shown.map(l => h('tr', {}, h('td', {}, h('a', { href: '#sales/' + l.id }, h('strong', {}, l.company))),
        h('td', {}, l.name || 'No name', h('div.small.soft', {}, l.email || 'No email')), h('td', {}, l.source), h('td.time', {}, l.created.slice(0, 10)), h('td', {}, l.score ?? 'Not yet'), h('td', {}, tag(l.status, STAGE[l.status])))),
        'No leads here. They come from the form on the website, or you can add one.'),
      h('h2', {}, 'Proposals'), table(['Proposal', 'Lead', 'Plan', 'Price', 'Date', 'Status'], d.sales.proposals.map(p => h('tr', {}, h('td', {}, h('a', { href: '#sales/' + p.lead_id }, p.title)),
        h('td', {}, all.find(l => l.id === p.lead_id)?.company), h('td', {}, planName(p.plan)), h('td', {}, money(p)), h('td.time', {}, p.updated.slice(0, 10)), h('td', {}, tag(p.status, PROPOSAL[p.status])))),
        'No proposals yet. Open a lead and ask for one.')];
  }

  function addLead() {
    const d = D(), client = drafts['lead-client'] || '';
    return h('form.panel.pad.form', { onsubmit: onsubmit(async (f, pressed) => {
      const made = await act('admin/lead', client ? { client: Number(client), message: value('lead-message') }
        : { company: value('lead-company'), name: value('lead-name'), email: value('lead-email'), website: value('lead-website'), message: value('lead-message'), consent: f.agreed.checked ? 'on' : '' }, pressed);
      if (made) { clear('lead-'); form = ''; go('sales/' + made.id); }
    }) },
    h('label', {}, 'Who is it?', field('select', 'lead-client', { onchange: () => draw(true) }, options([['', 'A new company'], ...d.clients.map(c => [String(c.id), 'Our client: ' + c.company])], client))),
    client ? null : [
      h('div.two', {}, line('Company', 'lead-company', { maxlength: 100, required: true }), line('Contact person', 'lead-name', { maxlength: 100 })),
      h('div.two', {}, line('Email', 'lead-email', { type: 'email' }), line('Website', 'lead-website', { placeholder: 'example.com' })),
      h('label.switch', {}, h('input', { type: 'checkbox', name: 'agreed' }), h('span', {}, 'They agreed to get emails from us'))],
    h('label', {}, 'What do they need?', field('textarea', 'lead-message', { rows: 3, maxlength: 1000, required: true })),
    h('div', {}, h('button.button', {}, 'Save the lead')));
  }

  const findLeads = () => h('form.panel.pad.form', { onsubmit: onsubmit(async (f, pressed) => {
    const made = await act('admin/find', { what: value('find-what') }, pressed);
    if (made) { clear('find-'); form = ''; go('tasks/' + made.id); }
  }) },
  h('label', {}, 'Which companies?', h('small', {}, 'The Lead Researcher looks for up to five on the web. It takes a few minutes.'),
    field('input', 'find-what', { maxlength: 100, required: true, placeholder: 'Independent bookshops in Riga' })),
  h('div', {}, h('button.button', {}, 'Start the search')));

  function leadPage(l) {
    const d = D(), key = `lead${l.id}-`, post = (body, pressed) => act('admin/lead-action', { lead: l.id, ...body }, pressed);
    const action = (text, body, kind) => button(text, 'admin/lead-action', { lead: l.id, ...body }, kind);
    return [h('p', {}, h('a', { href: '#sales' }, 'Back to sales')),
      h('div.row.between', {}, h('div', {}, h('h1', {}, l.company), h('p.soft', {}, `${l.source}, ${when(l.created)}`)),
        h('select.auto', { 'aria-label': 'Stage', onchange: e => post({ action: 'stage', status: e.target.value }) }, options(d.sales.stages.map(s => [s, s]), l.status))),
      h('div.two.align', {},
        h('section.panel.pad.stack', {}, h('h2', {}, 'Profile'),
          facts([['Contact', l.name || 'Unknown'], ['Email', l.email || 'Unknown'],
            ['Website', l.website ? h('a', { href: l.website, target: '_blank', rel: 'noopener noreferrer' }, l.website) : 'None'],
            ['Account', l.client_id ? h('a', { href: '#clients/' + l.client_id }, 'Has a client account') : 'None yet']]),
          l.message ? h('blockquote', {}, l.message) : null,
          h('label.switch', {}, h('input', { type: 'checkbox', checked: l.consent === 1, onchange: e => post({ action: 'consent', on: e.target.checked }) }), h('span', {}, 'Agreed to get emails from us')),
          h('div', {}, h('button.button.quiet', { type: 'button', onclick: async e => {
            if (confirm(`Delete everything about ${l.company}? This cannot be undone.`) && await post({ action: 'delete' }, e.currentTarget)) go('sales');
          } }, 'Delete this lead'))),
        h('section.panel.pad.stack', {}, h('h2', {}, 'Research'),
          l.busy ? h('p.typing', {}, 'The Outbound Strategist is working on this lead') : null,
          l.score === null ? h('p.soft', {}, 'Not scored yet.') : h('div.row', {}, h('span.big', {}, l.score), h('p', {}, l.reason)),
          l.busy ? null : h('div', {}, action(l.score === null ? 'Score this lead' : 'Score again', { action: 'score' }, '.quiet')),
          l.busy ? null : h('form.form', { onsubmit: onsubmit(async (f, pressed) => { if (await post({ action: 'propose', wish: value(key + 'wish') }, pressed)) { clear(key + 'wish'); draw(true); } }) },
            line('Wishes for the proposal', key + 'wish', { maxlength: 500, placeholder: 'You can leave this empty' }), h('div', {}, h('button.button', {}, 'Write a proposal'))))),
      ...d.sales.proposals.filter(p => p.lead_id === l.id).map(p => proposalCard(p, l)),
      h('div.two.align', {},
        h('section.panel', {}, h('h2.pad', {}, 'Follow-ups and meetings'),
          l.followups.length ? h('ul.list', {}, l.followups.map(f => h('li.row.between', {}, h('div', {}, h('strong', {}, `${f.kind}, ${f.day}`), h('div.small.soft', {}, `${f.note} (${f.who})`)),
            f.done ? tag('Done', 'ok') : action('Done', { action: 'done', id: f.id }, '.quiet')))) : h('p.empty', {}, 'Nothing is planned.'),
          h('form.pad.form', { onsubmit: onsubmit(async (f, pressed) => {
            if (await post({ action: 'follow-up', kind: f.kind.value, day: value(key + 'day'), note: value(key + 'plan') }, pressed)) { clear(key); draw(true); }
          }) },
          h('div.two', {}, h('label', {}, 'Type', field('select', key + 'kind', { name: 'kind' }, options(d.sales.kinds.map(k => [k, k])))), line('Day', key + 'day', { type: 'date', min: dayOf(new Date()), required: true })),
          line('What for?', key + 'plan', { maxlength: 300, required: true }), h('div', {}, h('button.button.quiet', {}, 'Plan it')))),
        h('section.panel', {}, h('h2.pad', {}, 'History'),
          h('form.pad.row.nowrap', { onsubmit: onsubmit(async (f, pressed) => { if (await post({ action: 'note', text: value(key + 'note') }, pressed)) { clear(key + 'note'); draw(true); } }) },
            field('input', key + 'note', { maxlength: 1000, placeholder: 'What happened?', 'aria-label': 'Note', required: true }), h('button.button.quiet', {}, 'Add')),
          h('ul.list', {}, l.events.map(e => h('li', {}, e.text, h('div.small.soft', {}, `${e.who}, ${when(e.time)}`))))))];
  }

  let editing = 0;

  function proposalCard(p, l) {
    const send = (text, action, kind) => button(text, 'admin/proposal', { id: p.id, action }, kind);
    const stop = () => { editing = 0; clear('prop-'); draw(true); };
    if (editing === p.id) {
      return h('form.panel.pad.form', { onsubmit: onsubmit(async (f, pressed) => {
        if (await act('admin/proposal', { id: p.id, action: 'save', title: value('prop-title'), price: Number(value('prop-price')), content: value('prop-content') }, pressed)) stop();
      }) },
      line('Title', 'prop-title', { maxlength: 120, required: true }), line(`Price a month, ${D().currency}`, 'prop-price', { type: 'number', min: 1, max: 100000, required: true }),
      h('label', {}, 'Text', field('textarea', 'prop-content', { rows: 14, maxlength: 6000, required: true })),
      h('div.row', {}, h('button.button', {}, 'Save'), h('button.button.quiet', { type: 'button', onclick: stop }, 'Cancel')));
    }
    const edit = () => { Object.assign(drafts, { 'prop-title': p.title, 'prop-price': String(p.price), 'prop-content': p.content }); editing = p.id; draw(true); };
    return h('article.panel.pad.stack', {}, h('div.row.between', {}, h('h2', {}, p.title), tag(p.status, PROPOSAL[p.status])),
      h('p.soft', {}, `${planName(p.plan)} plan, ${money(p)}`), markdown(p.content),
      ['Draft', 'Approved'].includes(p.status) ? h('div.row', {}, p.status === 'Draft' ? send('Approve', 'approve') : send(l.client_id ? 'Send to the client' : 'Send by email', 'send'),
        h('button.button.quiet', { type: 'button', onclick: edit }, 'Edit'), send('Reject', 'reject', '.quiet')) : null,
      p.status === 'Approved' && !l.client_id && !(l.email && l.consent) ? h('p.small', {}, 'This lead has not agreed to get emails. Contact them first, then mark the agreement in the profile.') : null);
  }

  // Accounts

  let account = 0;

  function users() {
    const d = D(), role = drafts['user-role'] || 'client', stop = () => { account = 0; clear('edit-'); draw(true); };
    const row = u => account === u.id
      ? h('tr', {}, h('td', {}, field('input', 'edit-name', { 'aria-label': 'Name', maxlength: 100 })), h('td', { colspan: 3 }, field('input', 'edit-email', { 'aria-label': 'Email', maxlength: 200 })),
        h('td', {}, h('div.row', {}, h('button.button', { type: 'button', onclick: async e => {
          if (await act('admin/user', { id: u.id, action: 'edit', name: value('edit-name'), email: value('edit-email') }, e.currentTarget)) stop();
        } }, 'Save'), h('button.button.quiet', { type: 'button', onclick: stop }, 'Cancel'))))
      : h('tr', {}, h('td', {}, h('strong', {}, u.name)), h('td', {}, u.email), h('td', {}, u.role === 'admin' ? 'Boss' : 'Client, ' + u.company),
        h('td', {}, h('div.row', {}, u.disabled ? tag('Switched off', 'bad') : tag('Active', 'ok'), u.mfa_on ? tag('Code on', 'ok') : null)),
        h('td', {}, h('div.row', {}, h('button.button.quiet', { type: 'button', onclick: () => { account = u.id; Object.assign(drafts, { 'edit-name': u.name, 'edit-email': u.email }); draw(true); } }, 'Edit'),
          u.id === d.user.id ? null : button(u.disabled ? 'Switch on' : 'Switch off', 'admin/user', { id: u.id, action: 'switch' }, '.quiet'),
          u.mfa_on && u.id !== d.user.id ? button('Switch the code off', 'admin/user', { id: u.id, action: 'mfa-off' }, '.quiet') : null)));
    return [h('h1', {}, 'Accounts'), table(['Name', 'Email', 'Role', 'Status', 'Change'], d.users.map(row), ''),
      h('form.panel.pad.form', { onsubmit: onsubmit(async (f, pressed) => {
        const body = { action: 'add', name: value('user-name'), email: value('user-email'), password: f.password.value, role: f.role.value };
        if (await act('admin/user', f.client ? { ...body, client: Number(f.client.value) } : body, pressed)) { clear('user-'); draw(true); }
      }) }, h('h2', {}, 'New account'),
      h('div.two', {}, line('Name', 'user-name', { maxlength: 100, required: true }), line('Email', 'user-email', { type: 'email', required: true })),
      h('div.two', {}, h('label', {}, 'Role', field('select', 'user-role', { name: 'role', onchange: () => draw(true) }, options([['client', 'Client'], ['admin', 'Boss']], role))),
        role === 'client' ? h('label', {}, 'Company', field('select', 'user-client', { name: 'client' }, options(d.clients.map(c => [c.id, c.company])))) : null),
      h('label', {}, 'Password', h('small', {}, 'At least 8 characters'), field('input', 'user-password', { name: 'password', type: 'password', minlength: 8, autocomplete: 'new-password', required: true })),
      h('div', {}, h('button.button', {}, 'Create account')))];
  }

  const waiting = () => D().sales.leads.filter(l => l.followups.some(f => !f.done && f.day <= dayOf(new Date()))).length + D().sales.proposals.filter(p => p.status === 'Draft').length;
  return { 'team-chat': ['Team chat', team], reports: ['Reports', reports], sales: ['Sales', sales, waiting], users: ['Accounts', users],
    security: ['Security', () => securityPage(ui, { table, facts, line, pdf }, secondStep(ui, D().user))] };
}
