import { h, api, tag, tone, plural, issueName, planCard } from './common.js';

const $ = id => document.getElementById(id);

const data = await api('catalog');
$('shift').append(...data.shift.map(([time, agent, task, status]) => h('li', {},
  h('time', { datetime: time.replace(' ', 'T') }, time.slice(11, 16)),
  h('div', {}, h('strong', {}, agent), h('span.what', {}, task)), tag(status, tone(status)))));
if (data.shift.length) {
  const day = new Date(data.shift.at(-1)[0].replace(' ', 'T'));
  $('shift-title').textContent = 'The latest shift, ' + day.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' });
}
$('service-list').append(...data.services.map(s => h('li', {}, h('h3', {}, s.name), h('p', {}, s.text))));
for (const p of data.plans) {
  const main = p.id === 'midnight';
  $(p.small ? 'small-plans' : 'plan-list').append(planCard(p, data.currency, main, h('a.button' + (main ? '.lamp' : p.small ? '.quiet' : ''), { href: '/login?plan=' + p.id }, 'Start with ' + p.name)));
}
const managers = ['client-manager', 'social-media-manager'];
$('others').append(...data.team.filter(a => !managers.includes(a.name)).map(a => h('li', {}, h('h3', {}, a.title), h('p', {}, a.task))));
if (data.role) {
  $('enter').href = data.role === 'admin' ? '/admin' : '/portal';
  $('enter').textContent = data.role === 'admin' ? 'Admin panel' : 'My portal';
}

if (location.hash.length > 1) $(location.hash.slice(1))?.scrollIntoView({ behavior: 'instant' });  // the page was shorter when the browser looked for it

$('check').addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.target.querySelector('button');
  button.disabled = true;
  $('found').replaceChildren(h('p.small', {}, 'Reading up to 5 pages of your site. This can take a minute.'));
  try {
    const r = await api('audit', { website: $('website').value });
    $('found').replaceChildren(h('div.found', {},
      h('div.row', {}, h('span.score', {}, r.score), h('p', {}, `out of 100 for ${plural(r.pages, 'page')}, with ${plural(r.issues, 'issue')} found`)),
      r.top.length ? h('ul', {}, r.top.map(i => h('li', {}, h('span', {}, issueName(i.code)), h('span.soft', {}, plural(i.pages, 'page'))))) : null,
      h('p.small.soft', {}, 'This is the score of our own crawler, not a Google score.'),
      h('a.button', { href: '#plans' }, r.issues ? 'Let us fix it' : 'See plans')));
  } catch (e) {
    $('found').replaceChildren(h('div.found', {}, h('p.error', {}, e.message)));
  }
  button.disabled = false;
});

$('ask').addEventListener('submit', async event => {
  event.preventDefault();
  const form = event.target, button = form.querySelector('button'), note = $('asked');
  button.disabled = true;
  note.className = note.textContent = '';
  try {
    await api('lead', Object.fromEntries(new FormData(form)));
    form.reset();
    note.textContent = 'Thank you. We got your request and will answer by email.';
  } catch (e) {
    note.className = 'error';
    note.textContent = e.message;
  }
  button.disabled = false;
});
