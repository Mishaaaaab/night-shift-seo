// Security page of the panel and the second sign-in step, which clients have on their Account page.
import { h, tag, when } from './common.js';

let setup = null, codes = null;

// The QR code arrives as rows of 0 and 1 and is drawn here, so the key never goes through another service.
function qr(rows) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  svg.setAttribute('viewBox', `-4 -4 ${rows.length + 8} ${rows.length + 8}`);
  svg.setAttribute('class', 'qr');
  svg.setAttribute('shape-rendering', 'crispEdges');
  svg.setAttribute('role', 'img');
  svg.setAttribute('aria-label', 'QR code for the authenticator app');
  path.setAttribute('d', rows.flatMap((row, y) => [...row].map((dot, x) => dot === '1' ? `M${x} ${y}h1v1h-1z` : '')).join(''));
  svg.append(path);
  return svg;
}

export function secondStep(ui, user) {
  const { act, field, drafts, draw } = ui;
  const forget = () => { for (const k of ['mfa-password', 'mfa-code']) delete drafts[k]; };
  const password = h('label', {}, 'Your password', field('input', 'mfa-password', { name: 'password', type: 'password', autocomplete: 'current-password', required: true }));
  const code = text => h('label', {}, text, field('input', 'mfa-code', { name: 'code', autocomplete: 'one-time-code', maxlength: 20, required: true }));
  const form = (work, ...inside) => h('form.form', { onsubmit: async e => {
    e.preventDefault();
    const f = e.target.elements, answer = await work(f, e.submitter);
    if (answer) { forget(); draw(true); }
  } }, inside);
  const box = (...inside) => h('section.panel.pad.stack', {}, h('div.row.between', {}, h('h2', {}, 'Second sign-in step'), user.mfa_on ? tag('On', 'ok') : tag('Off', 'warn')), inside);

  if (codes) return box(h('p', {}, 'Write these recovery codes down now. Each one works once if you lose your phone, and they are not shown again.'),
    h('ul.codes', {}, codes.map(c => h('li', {}, c))), h('div', {}, h('button.button', { type: 'button', onclick: () => { codes = null; draw(true); } }, 'I have written them down')));
  if (user.mfa_on) return box(h('p', {}, 'Signing in asks for your password and a code from your phone.'),
    h('details', { 'data-open': 'mfa' }, h('summary', {}, 'Switch it off'),
      form((f, pressed) => act('mfa', { action: 'off', password: f.password.value, code: f.code.value }, pressed), password, code('Code from the app'), h('div', {}, h('button.button.quiet', {}, 'Switch off')))));
  if (setup) return box(h('p', {}, setup.qr.length ? 'Scan this with an authenticator app, for example Google Authenticator, or type the key by hand.' : 'Type this key into an authenticator app, for example Google Authenticator.'),
    setup.qr.length ? qr(setup.qr) : null, h('p.key', {}, setup.key),
    form(async (f, pressed) => { const a = await act('mfa', { action: 'on', code: f.code.value }, pressed); if (a) { codes = a.codes; setup = null; } return a; },
      code('The six digits from the app'), h('div.row', {}, h('button.button', {}, 'Switch on'), h('button.button.quiet', { type: 'button', onclick: () => { setup = null; forget(); draw(true); } }, 'Cancel'))));
  return box(h('p', {}, 'Add a code from your phone to the password. A stolen password is then not enough to get in.'),
    form(async (f, pressed) => { const a = await act('mfa', { action: 'start', password: f.password.value }, pressed); if (a) setup = a; return a; }, password, h('div', {}, h('button.button', {}, 'Set it up'))));
}

export function securityPage(ui, { table, facts }, second) {
  const s = ui.data().security, { field, drafts, draw } = ui, wanted = drafts['log-level'] || '', find = (drafts['log-find'] || '').toLowerCase();
  const log = s.log.filter(e => (!wanted || e.level) && (!find || `${e.who} ${e.action} ${e.detail}`.toLowerCase().includes(find)));
  return [h('h1', {}, 'Security'),
    h('div.two.align', {},
      h('section.panel.pad.stack', {}, h('h2', {}, 'Protection'), facts([
        ['Audit log', s.broken ? tag(`Changed from entry ${s.broken}`, 'bad') : tag('Intact', 'ok')],
        ['Personal data', s.encrypted ? tag('Encrypted, AES-256', 'ok') : tag('Not encrypted: install requirements.txt', 'bad')],
        ['Backups', s.backups ? `${s.backups}, the last on ${when(s.last_backup)}` : 'None yet, one is made every night'],
        ['Sign-out', `After ${s.idle} minutes without activity`],
        ['Deleted after', `Log ${s.keep.log} days, old leads ${s.keep.leads} days, emails ${s.keep.mails} days`]])),
      second),
    h('div.row.between', {}, h('h2', {}, 'Audit log'), h('div.row.nowrap', {},
      field('input.auto', 'log-find', { 'aria-label': 'Search the log', placeholder: 'Search', oninput: () => draw(true) }),
      field('select.auto', 'log-level', { 'aria-label': 'Which entries', onchange: () => draw(true) }, [['', 'All entries'], ['warn', 'Only warnings']].map(([id, text]) => h('option', { value: id, selected: id === wanted }, text))))),
    table(['Number', 'Time', 'Who', 'What', 'Details', 'Address'], log.map(e => h('tr', {}, h('td', {}, e.id), h('td.time', {}, e.time), h('td', {}, e.who, e.role ? h('div.small.soft', {}, e.role) : null),
      h('td', {}, e.level ? tag(e.action, e.level === 'alert' ? 'bad' : 'warn') : e.action), h('td.wide', {}, e.detail), h('td.time', {}, e.ip))), 'No entries fit.')];
}
