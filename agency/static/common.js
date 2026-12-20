// Helpers shared by all pages. Text always goes in as text, never as HTML.

export function h(tag, props = {}, ...children) {
  const [name, ...classes] = tag.split('.');
  const el = document.createElement(name || 'div');
  if (classes.length) el.className = classes.join(' ');
  for (const [key, value] of Object.entries(props || {})) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (['value', 'selected', 'checked'].includes(key)) el[key] = value;
    else el.setAttribute(key, value === true ? '' : value);
  }
  el.append(...children.flat(3).filter(c => c !== undefined && c !== null && c !== false));
  return el;
}

// The panel asks for news all the time. Only a click, a key or scrolling keeps the session open.
let active = Date.now();
for (const what of ['pointerdown', 'keydown', 'scroll']) addEventListener(what, () => { active = Date.now(); }, { passive: true, capture: true });

export async function api(path, data) {
  let response;
  try {
    response = await fetch('/api/' + path, data === undefined ? { headers: Date.now() - active < 60000 ? { 'X-Active': '1' } : {} } : { method: 'POST', body: JSON.stringify(data) });
  } catch {
    throw new Error('The agency server is not running. Start it and try again.');
  }
  const answer = await response.json();
  if (!response.ok) throw Object.assign(new Error(answer.error), { status: response.status });
  return answer;
}

export const tone = status => ({ Done: 'ok', Completed: 'ok', 'Needs review': 'warn', 'To Approve': 'warn', 'In Progress': 'work', Failed: 'bad', Blocked: 'bad' })[status] || '';
export const tag = (text, kind = '') => h('span.tag' + (kind && '.' + kind), {}, text);
export const when = time => new Date(time.replace(' ', 'T')).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
export const plural = (n, word) => `${n} ${word}${n === 1 ? '' : 's'}`;

const ISSUES = {
  noindex: 'Hidden from search engines', broken_link: 'Broken links', missing_title: 'No title', duplicate_title: 'Same title as another page',
  long_title: 'Title too long', missing_description: 'No description', missing_h1: 'No main heading', multiple_h1: 'Several main headings',
  image_without_alt: 'Images without a description', missing_viewport: 'Not adapted for phones', missing_lang: 'Language not set',
  missing_canonical: 'No canonical address', missing_structured_data: 'No structured data', thin_content: 'Almost no text',
};
export const issueName = code => ISSUES[code] || code;

// A small Markdown reader for the employees' reports: headings, lists, tables, code, bold and links.
function inline(text) {
  return text.split(/(`[^`]+`|\*\*.+?\*\*|\[[^\]]+\]\(https?:\/\/[^\s)]+\))/).map(part => {
    if (/^`.+`$/.test(part)) return h('code', {}, part.slice(1, -1));
    if (/^\*\*.+\*\*$/.test(part)) return h('strong', {}, inline(part.slice(2, -2)));
    const link = part.match(/^\[([^\]]+)\]\((https?:.+)\)$/);
    return link ? h('a', { href: link[2], target: '_blank', rel: 'noopener noreferrer' }, link[1]) : part;
  });
}

export function markdown(source) {
  const lines = source.replace(/\r/g, '').split('\n'), doc = h('div.doc');
  const LIST = /^\s*([-*]|\d+[.)])\s+/, BLOCK = /^(#{1,6}\s|```|\||>|\s*([-*]|\d+[.)])\s+|(-{3,}|\*{3,})\s*$)/;
  const cells = line => line.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(c => c.trim().replace(/\\\|/g, '|'));
  let i = 0;
  while (i < lines.length) {
    const line = lines[i], heading = line.match(/^(#{1,6})\s+(.*)/);
    if (!line.trim() || /^(-{3,}|\*{3,})\s*$/.test(line)) { i++; continue; }
    if (line.startsWith('```')) {
      const code = [];
      for (i++; i < lines.length && !lines[i].startsWith('```'); i++) code.push(lines[i]);
      i++;
      doc.append(h('pre', {}, h('code', {}, code.join('\n'))));
    } else if (line.startsWith('>')) {
      const quote = [];
      for (; i < lines.length && lines[i].startsWith('>'); i++) quote.push(lines[i].replace(/^>\s?/, ''));
      doc.append(h('blockquote', {}, ...markdown(quote.join('\n')).childNodes));
    } else if (heading) {
      doc.append(h('h' + Math.min(heading[1].length + 1, 4), {}, inline(heading[2])));
      i++;
    } else if (line.startsWith('|')) {
      const table = [];
      for (; i < lines.length && lines[i].startsWith('|'); i++) if (!/^\|[\s:|-]+\|?\s*$/.test(lines[i])) table.push(cells(lines[i]));
      doc.append(h('div.scroll', {}, h('table', {},
        h('thead', {}, h('tr', {}, table[0].map(c => h('th', {}, inline(c))))),
        h('tbody', {}, table.slice(1).map(r => h('tr', {}, r.map(c => h('td', {}, inline(c)))))))));
    } else if (LIST.test(line)) {
      const list = h(/^\s*\d/.test(line) ? 'ol' : 'ul', /^\s*\d/.test(line) ? { start: parseInt(line) } : {});
      for (; i < lines.length && (LIST.test(lines[i]) || /^\s{2,}\S/.test(lines[i])); i++) {
        if (LIST.test(lines[i])) list.append(h('li', {}, inline(lines[i].replace(LIST, ''))));
        else list.lastChild.append(' ', ...inline(lines[i].trim()));
      }
      doc.append(list);
    } else {
      const text = [line];
      for (i++; i < lines.length && lines[i].trim() && !BLOCK.test(lines[i]); i++) text.push(lines[i]);
      doc.append(h('p', {}, inline(text.join(' '))));
    }
  }
  return doc;
}

export function planCard(plan, currency, featured, action) {
  return h('article.plan' + (featured ? '.featured' : '') + (plan.small ? '.little' : ''), {},
    h('h3', {}, plan.name), h('div.price', {}, currency + plan.price, h('small', {}, ' a month')), h('p', {}, plan.for),
    h('ul', {}, plan.includes.map(i => h('li', {}, i))), action);
}
