import { $, api, message } from '/ui.js';

for (const [form, endpoint, errorBox] of [
  [$('#login'), '/api/sign-in', $('#login-message')],
  [$('#register'), '/api/register', $('#register-error')],
]) {
  form.onsubmit = async event => {
    event.preventDefault();
    event.submitter.disabled = true;
    message(errorBox, '');
    try {
      await api(endpoint, Object.fromEntries(new FormData(form)));
      form.reset();
      if (endpoint === '/api/sign-in') location.reload();
      else message($('#register-message'), 'Your account request is awaiting approval.');
    } catch (error) {
      message(errorBox, error.message);
    } finally {
      event.submitter.disabled = false;
    }
  };
}
