// Runs synchronously in <head>, before CSS/body paint. This is the only stored preference.
(() => {
  const key = 'majlis.theme';
  const valid = value => value === 'dark' || value === 'light';
  let selected = 'light';
  try { const saved = localStorage.getItem(key); if (valid(saved)) selected = saved; } catch { /* Storage can be blocked by browser policy. */ }
  function sync() {
    const button = document.getElementById('theme');
    if (button) {
      button.setAttribute('aria-label', `Switch to ${selected === 'dark' ? 'light' : 'dark'} mode`);
      button.setAttribute('aria-pressed', String(selected === 'dark'));
      button.title = selected === 'dark' ? 'Switch to light mode' : 'Switch to dark mode';
    }
  }
  function apply(value) {
    selected = value;
    document.documentElement.classList.toggle('dark', selected === 'dark');
    document.querySelector('meta[name="theme-color"]')?.setAttribute('content', selected === 'dark' ? '#112521' : '#f5f4ef');
    sync();
  }
  apply(selected);
  window.MajlisTheme = Object.freeze({
    sync,
    toggle() {
      apply(selected === 'dark' ? 'light' : 'dark');
      try { localStorage.setItem(key, selected); } catch { /* Current-page theme still works. */ }
    }
  });
  window.addEventListener('storage', event => {
    if (event.key === key && (event.newValue === null || valid(event.newValue))) apply(event.newValue || 'light');
  });
})();
