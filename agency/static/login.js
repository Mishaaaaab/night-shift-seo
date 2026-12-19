import { h, api } from './common.js';

const signIn = document.getElementById('login'), signUp = document.getElementById('signup'), demo = document.getElementById('demo');
const enter = role => { location.href = role === 'admin' ? '/admin' : '/portal'; };

function connect(form, path) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('button'), error = form.querySelector('.error');
    button.disabled = true;
    error.textContent = '';
    try {
      enter((await api(path, Object.fromEntries(new FormData(form)))).role);
    } catch (e) {
      error.textContent = e.message;
      button.disabled = false;
    }
  });
}
connect(signIn, 'login');
connect(signUp, 'signup');

const { plans, currency, public: online } = await api('catalog');
if (online) {
  document.getElementById('where').textContent = 'Your account is stored on our server, and chat messages go to Claude for an answer. Do not enter anything secret.';
  document.getElementById('demo-note').textContent = 'Choose an account, then type the demo password. The agency owner gives it to you.';
}
const wanted = new URLSearchParams(location.search).get('plan');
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
