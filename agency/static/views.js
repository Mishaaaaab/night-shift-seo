// The score chart, the post calendar, the monthly report and the star rating.
import { h, when, plural, markdown } from './common.js';

function svg(name, props, ...children) {
  const el = document.createElementNS('http://www.w3.org/2000/svg', name);
  for (const [key, value] of Object.entries(props)) el.setAttribute(key, value);
  el.append(...children);
  return el;
}

const two = n => String(n).padStart(2, '0');
export const dayOf = d => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
export const thisMonth = () => dayOf(new Date()).slice(0, 7);
export const monthName = m => new Date(m + '-01T00:00').toLocaleDateString('en-GB', { month: 'long', year: 'numeric' });
const shortDay = day => new Date(day.slice(0, 10) + 'T00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });

// Site score: one line, checks at even steps. Pointing at the chart, or arrow keys, shows each check.
export function scoreChart(scores) {
  if (!scores.length) return h('p.soft', {}, 'No checks yet. The website is read once a day.');
  const points = scores.slice(-60), W = 640, H = 220, left = 34, right = 46, top = 16, bottom = 28;
  const x = i => points.length === 1 ? (left + W - right) / 2 : left + i * (W - left - right) / (points.length - 1);
  const y = score => top + (100 - score) * (H - top - bottom) / 100;
  const drawing = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart', role: 'img', tabindex: 0,
    'aria-label': `Site score from ${points[0].score} on ${shortDay(points[0].time)} to ${points.at(-1).score} on ${shortDay(points.at(-1).time)}` });
  for (const tick of [0, 50, 100]) {
    drawing.append(svg('line', { x1: left, x2: W - right, y1: y(tick), y2: y(tick), class: 'grid' }),
      svg('text', { x: left - 8, y: y(tick) + 4, 'text-anchor': 'end' }, tick));
  }
  if (points.length > 1) drawing.append(svg('path', { class: 'line', d: 'M' + points.map((p, i) => `${x(i)},${y(p.score)}`).join('L') }));
  const cross = svg('line', { y1: top, y2: H - bottom, class: 'cross', visibility: 'hidden' });
  const dot = svg('circle', { r: 6, class: 'dot', visibility: 'hidden' });
  drawing.append(cross, ...(points.length <= 12 ? points.map((p, i) => [p, i]) : [[points.at(-1), points.length - 1]]).map(([p, i]) => svg('circle', { cx: x(i), cy: y(p.score), r: 5, class: 'dot' })), dot,
    svg('text', { x: x(points.length - 1) + 12, y: y(points.at(-1).score) + 5, class: 'end' }, points.at(-1).score),
    svg('text', { x: x(0), y: H - 8, 'text-anchor': points.length > 1 ? 'start' : 'middle' }, shortDay(points[0].time)));
  if (points.length > 1) drawing.append(svg('text', { x: x(points.length - 1), y: H - 8, 'text-anchor': 'end' }, shortDay(points.at(-1).time)));

  const tip = h('div.tip', { hidden: true }), box = h('div.chartbox', {}, drawing, tip);
  let at = points.length - 1;
  const show = i => {
    at = Math.max(0, Math.min(points.length - 1, i));
    const p = points[at];
    for (const [el, props] of [[cross, { x1: x(at), x2: x(at) }], [dot, { cx: x(at), cy: y(p.score) }]]) {
      for (const [k, v] of Object.entries({ ...props, visibility: 'visible' })) el.setAttribute(k, v);
    }
    tip.replaceChildren(h('strong', {}, p.score), ` ${plural(p.issues, 'issue')}, ${plural(p.pages, 'page')}`, h('div', {}, when(p.time)));
    tip.hidden = false;
    tip.style.left = Math.min(78, Math.max(0, x(at) / W * 100 - 12)) + '%';
  };
  const hide = () => { tip.hidden = true; for (const el of [cross, dot]) el.setAttribute('visibility', 'hidden'); };
  drawing.addEventListener('pointermove', e => {
    const r = drawing.getBoundingClientRect(), px = (e.clientX - r.left) / r.width * W;
    show(points.length > 1 ? Math.round((px - left) / (W - left - right) * (points.length - 1)) : 0);
  });
  drawing.addEventListener('pointerleave', hide);
  drawing.addEventListener('focus', () => show(at));
  drawing.addEventListener('blur', hide);
  drawing.addEventListener('keydown', e => {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') { e.preventDefault(); show(at + (e.key === 'ArrowLeft' ? -1 : 1)); }
  });
  return h('div.stack', {}, box, h('details', { 'data-open': 'checks' }, h('summary', {}, 'All checks'), h('div.scroll', {}, h('table', {},
    h('thead', {}, h('tr', {}, ['Time', 'Score', 'Issues', 'Pages'].map(c => h('th', {}, c)))),
    h('tbody', {}, points.slice().reverse().map(p => h('tr', {}, h('td.time', {}, when(p.time)), h('td', {}, p.score), h('td', {}, p.issues), h('td', {}, p.pages))))))));
}

// One bar for each name, with the number written next to it.
export function bars(items) {
  const most = Math.max(1, ...items.map(i => i[1]));
  return h('ul.bars', {}, items.map(([name, n]) => {
    const fill = h('i');
    fill.style.width = n / most * 100 + '%';
    return h('li', {}, h('span', {}, name), h('div.track', {}, fill), h('b', {}, n));
  }));
}

// One column for each day. The number stands above a column, days without work stay empty.
export function columns(items) {
  const W = 640, H = 220, top = 26, bottom = 28, most = Math.max(1, ...items.map(i => i[1])), step = W / items.length, wide = Math.min(44, step * .7);
  const drawing = svg('svg', { viewBox: `0 0 ${W} ${H}`, class: 'chart days', role: 'img', 'aria-label': items.map(([day, n]) => `${shortDay(day)}: ${n}`).join(', ') });
  drawing.append(svg('line', { x1: 0, x2: W, y1: H - bottom, y2: H - bottom, class: 'grid' }));
  items.forEach(([day, n], i) => {
    const x = step * (i + .5), tall = n / most * (H - top - bottom);
    if (n) {
      drawing.append(svg('rect', { x: x - wide / 2, y: H - bottom - tall, width: wide, height: tall, rx: 3, class: 'column' }, svg('title', {}, `${shortDay(day)}: ${n}`)),
        svg('text', { x, y: H - bottom - tall - 7, 'text-anchor': 'middle', class: 'value' }, n));
    }
    if (items.length < 10 || i % 5 === 2) drawing.append(svg('text', { x, y: H - 8, 'text-anchor': 'middle' }, shortDay(day)));
  });
  return drawing;
}

// Posts of one month. `name` says what to write in a cell, `open` is called with the chosen post.
let month = thisMonth();
export function calendar(posts, name, open, redraw) {
  const move = n => { const d = new Date(month + '-01T00:00'); d.setMonth(d.getMonth() + n); month = dayOf(d).slice(0, 7); redraw(); };
  const first = new Date(month + '-01T00:00'), start = new Date(first), today = dayOf(new Date());
  start.setDate(1 - (first.getDay() + 6) % 7);  // weeks start on Monday
  const days = [];
  for (const d = new Date(start); days.length % 7 || days.length < 28 || dayOf(d).slice(0, 7) === month; d.setDate(d.getDate() + 1)) days.push(dayOf(d));
  const shown = posts.filter(p => p.day && p.status !== 'rejected');
  return h('section.panel.pad.stack', {},
    h('div.row.between', {}, h('h2', {}, monthName(month)), h('div.row', {},
      h('button.button.quiet', { type: 'button', onclick: () => move(-1), 'aria-label': 'Previous month' }, 'Back'),
      h('button.button.quiet', { type: 'button', onclick: () => move(1), 'aria-label': 'Next month' }, 'Next'))),
    h('div.calendar', {}, ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map(d => h('div.weekday', { 'aria-hidden': 'true' }, d)), days.map(day => {
      const here = shown.filter(p => p.day === day);
      return h('div.day' + (day.slice(0, 7) !== month ? '.out' : '') + (day === today ? '.today' : '') + (here.length ? '.busy' : ''), {},
        h('span.date', {}, h('span.wide', {}, Number(day.slice(8))), h('span.narrow', {}, shortDay(day))),
        here.map(p => h('button.slot.' + p.status, { type: 'button', onclick: () => open(p), title: p.text.slice(0, 120) }, name(p))));
    })),
    h('div.row.small.keys', {}, h('span.key.draft', {}, 'Waiting for approval'), h('span.key.approved', {}, 'Approved'), h('span.key.published', {}, 'Published')));
}

export const stars = (n, label) => h('span.stars', { role: 'img', 'aria-label': label || `${n} out of 5` }, '★'.repeat(Math.round(n)), h('span', {}, '★'.repeat(5 - Math.round(n))));

// Monthly report, the same for the client and the admin panel.
export const report = { month: thisMonth() };
export function reportView(c, redraw, tools) {
  const months = [...new Set([thisMonth(), c.created.slice(0, 7), ...c.scores.map(s => s.time.slice(0, 7)), ...c.tasks.filter(t => t.status === 'done').map(t => t.updated.slice(0, 7))])].sort().reverse();
  if (!months.includes(report.month)) report.month = months[0];
  const m = report.month, inside = time => time.startsWith(m);
  const done = c.tasks.filter(t => t.status === 'done' && inside(t.updated)), rated = done.filter(t => t.rating);
  const posts = c.posts.filter(p => ['approved', 'published'].includes(p.status) && inside(p.day || p.updated));
  const scores = c.scores.filter(s => inside(s.time)), before = c.scores.filter(s => s.time < m).at(-1), from = before || scores[0], to = scores.at(-1);
  const number = (n, text) => h('div', {}, h('b', {}, n), text);
  return [h('div.row.between', {}, h('div', {}, h('h1', {}, `Report, ${monthName(m)}`), h('p.soft', {}, c.company)),
    h('div.row.noprint', {}, months.length > 1 ? h('select.auto', { 'aria-label': 'Month', onchange: e => { report.month = e.target.value; redraw(); } },
      months.map(x => h('option', { value: x, selected: x === m }, monthName(x)))) : null, tools(m),
      h('button.button.quiet', { type: 'button', onclick: () => print() }, 'Print or save as PDF'))),
  h('section.numbers', {}, number(done.length, done.length === 1 ? 'task finished' : 'tasks finished'), number(posts.length, posts.length === 1 ? 'post approved' : 'posts approved'),
    number(to ? (from !== to && from.score !== to.score ? `${from.score} to ${to.score}` : to.score) : 'None', 'site score'),
    number(rated.length ? (rated.reduce((s, t) => s + t.rating, 0) / rated.length).toFixed(1) : 'None', 'average rating')),
  c.summaries[m] ? h('section.panel.pad.stack', {}, h('h2', {}, 'In short'), markdown(c.summaries[m]), h('p.small.soft', {}, 'Written by the Performance Analyst, AI')) : null,
  h('section.panel.pad.stack', {}, h('h2', {}, 'Site score'), h('p.small.soft', {}, 'From 0 to 100 on our own crawler. This is not a Google score.'), scoreChart(c.scores)),
  h('section.panel', {}, h('h2.pad', {}, 'Finished work'), done.length ? h('ul.list', {}, done.map(t => h('li.row.between', {},
    h('div', {}, h('strong', {}, t.title), h('div.small.soft', {}, `${t.agent_title || t.agent}, ${when(t.updated)}`)), t.rating ? stars(t.rating) : null)))
    : h('p.empty', {}, 'No finished work in this month.'))];
}
