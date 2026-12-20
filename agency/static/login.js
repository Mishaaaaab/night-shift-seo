import { h, api, markdown } from './common.js';

const signIn = document.getElementById('login'), signUp = document.getElementById('signup'), demo = document.getElementById('demo'), second = document.getElementById('code');
const enter = role => { location.href = role === 'admin' ? '/admin' : '/portal'; };

function connect(form, path) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('button'), error = form.querySelector('.error');
    button.disabled = true;
    error.textContent = '';
    try {
      const answer = await api(path, Object.fromEntries(new FormData(form)));
      if (!answer.mfa) { enter(answer.role); return; }
      second.elements.ticket.value = answer.mfa;
      signIn.hidden = demo.hidden = true;
      second.hidden = false;
      second.elements.code.focus();
    } catch (e) {
      error.textContent = e.message;
      button.disabled = false;
    }
  });
}
connect(signIn, 'login');
connect(signUp, 'signup');
connect(second, 'login-code');
document.getElementById('why').hidden = !new URLSearchParams(location.search).has('again');

const { plans, currency, public: online } = await api('catalog');
if (online) {
  document.getElementById('where').textContent = 'Your account is stored on our server, and chat messages go to Claude for an answer. Do not enter anything secret.';
  document.getElementById('demo-note').textContent = 'Choose an account, then type the demo password. The agency owner gives it to you.';
}
let wanted = new URLSearchParams(location.search).get('plan');
const token = location.hash.startsWith('#offer=') ? location.hash.slice(7) : '';  // from the link in a proposal email
if (token) {
  const box = document.getElementById('offer');
  wanted = 'midnight';
  box.hidden = false;
  try {
    const o = await api('offer', { token });
    wanted = o.plan;
    box.append(h('h2', {}, o.title), h('p.soft', {}, `${o.currency}${o.price} a month`), markdown(o.content), h('p', {}, 'Create an account to accept or decline it on the Proposals page.'));
    for (const key of ['company', 'website', 'name', 'email']) signUp.elements[key].value = o[key] || '';
    signUp.elements.offer.value = token;
  } catch (e) {
    box.append(h('p.error', {}, e.message));
  }
}
if (wanted) {
  signUp.elements.plan.append(...plans.map(p => h('option', { value: p.id, selected: p.id === wanted }, `${p.name}, ${currency}${p.price} a month`)));
  signIn.hidden = demo.hidden = true;
  signUp.hidden = false;
  document.title = 'Create an account: Night Shift SEO';
} else {
  for (const account of await api('demo')) {
    demo.append(h('button.button.quiet', { type: 'button', onclick: () => {
      signIn.elements.email.value = account.email;
      signIn.elements.password.value = account.password || '';
      if (account.password) signIn.requestSubmit(); else signIn.elements.password.focus();
    } }, account.role === 'admin' ? 'Enter as the agency owner' : 'Enter as a client, Night Heron Coffee'));
  }
}
