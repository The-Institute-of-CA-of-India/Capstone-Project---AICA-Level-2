import { api } from '../api.js';
import { h } from '../ui.js';

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
/** A tab left open from an earlier start is no longer connected; say so in plain words. */
const explain = (e) => (e.status === 0 ? 'This is an old page. It is not connected to CAERPPRO any more, and nothing was saved. Close this tab, double-click CAERPPRO, and fill in the new page that opens.' : e.message);
const mark = (required) => h('span', { class: required ? 'must' : 'may' }, required ? 'Mandatory' : 'Optional');
/** One box: name, whether it is required, and an example in brackets. */
function box(label, name, example, extra = {}) {
  const { rows, options, ...rest } = extra, required = !!rest.required;
  const input = options ? h('select', { name, required }, h('option', { value: '' }, 'Choose…'), options.map((x) => h('option', { value: x }, x)))
    : rows ? h('textarea', { name, rows, autocomplete: 'off' }) : h('input', { name, type: 'text', autocomplete: 'off', ...rest });
  return h('label', null, h('span', { class: 'cap' }, label, mark(required)), input, example && h('span', { class: 'muted small hint' }, `(${example})`));
}
const part = (title, text) => [h('h2', { class: 'part' }, title), text && h('p', { class: 'muted small' }, text)];
const choice = (name, value, title, text, checked) => h('label', { class: 'choice' }, h('input', { type: 'radio', name, value, checked }), h('span', null, h('b', null, title), h('span', { class: 'muted small' }, text)));
const RULES = [['12 or more characters', (p) => p.length >= 12], ['A letter (A to Z)', (p) => /[a-z]/i.test(p)], ['A number (0 to 9)', (p) => /\d/.test(p)], ['A special character (@ # $ ! %)', (p) => /[^A-Za-z0-9\s]/.test(p)]];

/** The page shown until the first account exists. `opened` signs in, or shows the sign-in page if that is not possible. */
export function setupView({ brand, testData, states, show, opened }) {
  const error = h('div', { class: 'error', role: 'alert', hidden: true });
  const fail = (message) => { error.textContent = message; error.hidden = !message; if (message) error.scrollIntoView({ block: 'nearest' }); };
  const checks = RULES.map(([text]) => h('li', null, text));
  const same = h('span', { class: 'small hint' });
  const watch = () => {
    const { password, again } = form.elements;
    RULES.forEach(([, ok], i) => checks[i].classList.toggle('ok', ok(password.value)));
    same.textContent = again.value ? (again.value === password.value ? '✓ Both passwords are the same' : 'The two passwords are different') : '';
    same.classList.toggle('ok', !!again.value && again.value === password.value);
  };
  const passwords = h('div', { class: 'two', oninput: watch },
    h('div', null, box('Password', 'password', 'must pass all four checks shown here', { type: 'password', autocomplete: 'new-password', required: true }), h('ul', { class: 'rules' }, checks)),
    h('div', null, box('Type the password again', 'again', '', { type: 'password', autocomplete: 'new-password', required: true }), same));

  const steps = testData ? 'Step 1 of 2' : null, next = h('button', { class: 'primary' }, testData ? 'Next' : 'Create account and open');
  const first = h('div', null,
    steps && h('p', { class: 'step' }, steps),
    h('h1', null, 'Create your master details'),
    h('p', { class: 'muted' }, 'You do this only once. Fill in the boxes marked Mandatory. Optional boxes can be left blank and added later under Masters > Firm.'),
    h('details', { class: 'old' }, h('summary', null, 'I already use an older CAERPPRO. Bring my data from it'), oldData()),
    part('1. Your sign-in', 'You will be the Firm Owner. You can add your staff later.'),
    h('div', { class: 'two' }, box('Your name', 'name', 'example: Ravi Kumar', { required: true, autocomplete: 'name' }), box('Email ID (this is your User ID)', 'email', 'example: name@gmail.com', { type: 'email', required: true, autocomplete: 'username' })),
    passwords,
    h('label', { class: 'tick' }, h('input', { type: 'checkbox', onchange: (e) => passwords.querySelectorAll('input').forEach((i) => { i.type = e.target.checked ? 'text' : 'password'; }) }), 'Show the password'),
    h('p', { class: 'small' }, h('b', null, 'Write your password down and keep it safe. '), 'It cannot be recovered by email.'),
    part('2. Firm profile', 'Printed on quotations, invoices and receipts.'),
    h('div', { class: 'two' }, box('Firm name', 'firm', 'example: Kumar & Associates', { required: true }), box('Head office city', 'branch', 'example: Chennai', { required: true })),
    box('Address', 'address', 'example: 12 Main Road, T Nagar, Chennai 600017', { rows: 2 }),
    h('div', { class: 'two' }, box('State', 'state', '', { options: states }), box('Phone', 'phone', 'example: 98765 43210', { type: 'tel' }),
      box('Firm email', 'firm_email', 'example: office@gmail.com', { type: 'email' }), box('Website', 'website', 'example: www.kumarca.in'),
      box('Firm registration no. (FRN)', 'registration_no', 'example: 012345S'), box('GSTIN', 'gstin', '15 characters. Needed before you issue GST invoices', { maxlength: 15, class: 'upper' }),
      box('PAN', 'pan', 'example: AAAAA9999A', { maxlength: 10, class: 'upper' })),
    part('3. Bank and signatory', 'Printed on invoices so that clients can pay you.'),
    h('div', { class: 'two' }, box('Account name', 'bank_account_name', 'example: Kumar & Associates'), box('Bank', 'bank_name', 'example: State Bank of India'), box('Bank branch', 'bank_branch', 'example: T Nagar'),
      box('Account number', 'bank_account_no', '6 to 20 digits, no spaces', { maxlength: 20 }), box('Account type', 'bank_account_type', '', { options: ['Current', 'Savings', 'Overdraft / Cash credit'] }),
      box('IFSC', 'bank_ifsc', '11 characters, example: SBIN0001234', { maxlength: 11, class: 'upper' }), box('UPI ID', 'upi_id', 'example: kumarca@upi'),
      box('Signatory name', 'signatory', 'example: CA Ravi Kumar'), box('Signatory title', 'signatory_title', 'example: Partner, M. No. 123456')),
    part('4. Who will use it?'),
    choice('network', 'local', 'Only this computer', 'Simplest. You can change this later in Settings.', true),
    choice('network', 'office', 'Other computers in the office too', 'Over the office network. Chrome shows a security notice the first time.'),
    h('label', { class: 'tick' }, h('input', { type: 'checkbox', name: 'shortcut', checked: true }), 'Put a CAERPPRO shortcut on the Desktop'),
    next);

  const create = h('button', { class: 'primary' }, 'Create account and open');
  const second = h('div', { hidden: true },
    h('p', { class: 'step' }, 'Step 2 of 2'),
    h('h1', null, 'Do you want to load test data?'),
    h('p', { class: 'muted' }, 'This is optional. Test data is read from the Test_Data folder beside the program.'),
    choice('test_data', 'yes', 'Yes, load test data', 'Fictional staff, clients, work, register entries, invoices and receipts. Follow the guide How_To_Test in the same folder. When you finish, open Settings > This computer > Finish testing. Your own office then opens, empty, with this same sign-in.'),
    choice('test_data', 'no', 'No, start with my own data', 'Your office opens empty, ready for real work.', true),
    h('div', { class: 'actions' }, h('button', { type: 'button', onclick: () => go(1) }, 'Back'), create));
  const form = h('form', { class: 'card setup' }, brand(), first, second, error);
  const go = (n) => { fail(''); first.hidden = n !== 1; second.hidden = n !== 2; scrollTo(0, 0); };

  function oldData() {
    const folder = h('input', { type: 'text', autocomplete: 'off', placeholder: 'D:\\CAERPPRO_ver1.0' }), note = h('div', { class: 'error', role: 'alert', hidden: true });
    const bring = h('button', { type: 'button', onclick: async () => {
      note.hidden = true; bring.disabled = true; bring.textContent = 'Copying your data…';
      try {
        const r = await api.post('setup/bring', { folder: folder.value, shortcut: form.elements.shortcut.checked }), c = r.counts;
        await finished(r, null, `Your data is here: ${c.staff} staff, ${c.clients} clients, ${c.work} work items, ${c.invoices} invoices. Sign in with your usual User ID and password.`);
      } catch (e) { note.textContent = explain(e); note.hidden = false; bring.disabled = false; bring.textContent = 'Bring my data'; }
    } }, 'Bring my data');
    return h('div', null,
      h('p', { class: 'small' }, 'Close the older CAERPPRO first. Then open its folder in File Explorer, click the address bar, copy the address and paste it here. The older folder is only read, never changed.'),
      h('label', null, h('span', { class: 'cap' }, 'Folder of the older CAERPPRO'), folder, h('span', { class: 'muted small hint' }, '(the folder that contains the older program and its "data" folder)')), note, bring);
  }

  async function finished(result, account, message) {
    if (result.network === 'office') return officeReady(show, brand);
    for (let i = 0; i < 60; i++) {
      await wait(500);
      const config = await api.get('config').catch(() => null);
      if (config && !config.setup) return opened(account, message);
    }
    return fail('The account was created, but the app did not open again. Double-click CAERPPRO once more.');
  }
  form.addEventListener('submit', async (e) => {
    e.preventDefault(); fail('');
    const body = Object.fromEntries(new FormData(form)), buttons = [...form.querySelectorAll('button')], last = !testData || !second.hidden, label = (last ? (testData ? create : next) : next), text = label.textContent;
    body.shortcut = body.shortcut === 'on'; body.test_data = !!testData && body.test_data === 'yes';
    buttons.forEach((b) => { b.disabled = true; });
    if (last) label.textContent = body.test_data ? 'Loading test data…' : 'Preparing your office…';
    const restore = () => { buttons.forEach((b) => { b.disabled = false; }); label.textContent = text; };
    try {
      if (!last) { await api.post('setup/check', body); restore(); return go(2); }
      const result = await api.post('setup', body);
      return await finished(result, { email: body.email, password: body.password });
    } catch (err) {
      restore();
      const field = Object.keys(err.fields ?? {}).map((k) => form.elements[k]).find((x) => x && first.contains(x));
      if (field && !second.hidden) go(1);
      fail(explain(err));
      return field?.focus();
    }
  });
  show(form);
  form.elements.name.focus({ preventScroll: true });
}

// The office address uses this office's own certificate, which Chrome does not know yet.
export async function officeReady(show, brand) {
  const go = h('a', { class: 'button primary', href: `https://localhost:${location.port}/`, hidden: true }, 'Continue to sign in');
  const note = h('p', { class: 'muted' }, 'Starting the office network…');
  show(h('div', { class: 'card setup' }, brand(), h('h1', null, 'Your office is ready'),
    h('p', null, 'Chrome will show ', h('b', null, '"Your connection is not private"'), ' the first time. This is expected: your office uses its own certificate.'),
    h('p', null, 'On that page choose ', h('b', null, 'Advanced'), ', then ', h('b', null, 'Proceed to localhost'), '. Do this only for your own office address.'),
    note, go));
  await wait(4000);
  note.remove(); go.hidden = false; go.focus();
}
