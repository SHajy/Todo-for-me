/* In-app reminders: poll GET /reminders/due/, show a toast + (when allowed) a system notification. */
(() => {
  const URL = (T.data.urls && T.data.urls.reminders_due) || '/reminders/due/';
  const shown = new Set();
  const POLL_MS = 60000;

  const notify = item => {
    if ('Notification' in window && Notification.permission === 'granted') {
      try {
        const n = new Notification(item.title, { tag: 'reminder-' + item.id });
        n.onclick = () => { window.focus(); location.href = item.url; };
      } catch (e) { /* some Android WebViews throw */ }
    }
    T.toast(item.title, { ms: 9000 });
    T.announce(item.title);
  };

  const poll = async () => {
    if (document.hidden) return;
    try {
      const res = await fetch(URL, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } });
      if (!res.ok) return;
      const data = await res.json();
      for (const item of data.items || []) {
        if (shown.has(item.id)) continue;
        shown.add(item.id);
        notify(item);
        T.post('/reminders/' + item.id + '/seen/', {}).catch(() => shown.delete(item.id));
      }
    } catch (e) { /* offline: try again next tick */ }
  };

  const wireButton = root => {
    T.$$('[data-enable-notify]', root).forEach(btn => {
      if (!('Notification' in window) || Notification.permission !== 'default') return;
      btn.hidden = false;
      btn.addEventListener('click', async () => { await Notification.requestPermission(); btn.hidden = true; }, { once: true });
    });
  };
  document.addEventListener('htmx:afterSwap', e => wireButton(e.target));

  document.addEventListener('DOMContentLoaded', () => {
    if (!document.getElementById('app-data')) return;
    setTimeout(poll, 3000);
    setInterval(poll, POLL_MS);
    document.addEventListener('visibilitychange', () => { if (!document.hidden) poll(); });
  });
})();
