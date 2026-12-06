// Active only while a run is in progress in this tab.
// alert(): suppressed. confirm(): answered OK, but only between opening a client
// and reading the password. prompt(), and confirms at any other time, are left to you.
(() => {
  const nativeAlert = window.alert, nativeConfirm = window.confirm;
  const on = k => { try { return sessionStorage.getItem(k) === '1'; } catch (e) { return false; } };
  window.alert = function (msg) {
    if (!on('cpxRunning')) return nativeAlert.call(window, msg);
  };
  window.confirm = function (msg) {
    if (!(on('cpxRunning') && on('cpxAcceptOK'))) return nativeConfirm.call(window, msg);
    try {
      const log = JSON.parse(sessionStorage.getItem('cpxConfirms') || '[]');
      log.push(String(msg).replace(/\s+/g, ' ').trim().slice(0, 150));
      sessionStorage.setItem('cpxConfirms', JSON.stringify(log));
    } catch (e) {}
    return true;
  };
})();
