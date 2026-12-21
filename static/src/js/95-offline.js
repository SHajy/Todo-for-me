/* Offline: IndexedDB queue for quick-add (carries client_id so the server de-duplicates) + service worker. */
(() => {
  const open = () => new Promise((res, rej) => {
    const rq = indexedDB.open('todo-offline', 1);
    rq.onupgradeneeded = () => rq.result.createObjectStore('quickadd', { keyPath: 'client_id' });
    rq.onsuccess = () => res(rq.result); rq.onerror = () => rej(rq.error);
  });
  const tx = async (mode, fn) => {
    const db = await open();
    return new Promise((res, rej) => {
      const t = db.transaction('quickadd', mode), st = t.objectStore('quickadd'), out = fn(st);
      t.oncomplete = () => res(out && out.result); t.onerror = () => rej(t.error);
    });
  };
  T.queueAdd = payload => tx('readwrite', st => st.put(payload)).then(registerSync);
  const all = () => tx('readonly', st => st.getAll());
  const drop = cid => tx('readwrite', st => st.delete(cid));

  let flushing = false;
  T.flushQueue = async () => {
    if (flushing || !navigator.onLine || !window.indexedDB) return;
    flushing = true; let sent = 0;
    try {
      for (const item of (await all()) || []) {
        let r;
        try { r = await T.post(T.data.urls.quick_add, item); } catch (e) { break; }
        if (r.ok || r.status === 400) { await drop(item.client_id); if (r.ok) sent++; } else break;
      }
    } finally { flushing = false; }
    if (sent) { T.toast(T.t('synced')); T.changed(); }
  };
  function registerSync() {
    if ('serviceWorker' in navigator && navigator.serviceWorker.ready) {
      navigator.serviceWorker.ready.then(reg => reg.sync && reg.sync.register('todo-quickadd')).catch(() => {});
    }
  }
  addEventListener('online', () => { T.toast(T.t('online')); T.flushQueue(); });
  addEventListener('offline', () => T.toast(T.t('offline'), { error: true }));
  if ('serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.addEventListener('message', e => { if (e.data === 'todo-flush') T.flushQueue(); });
    navigator.serviceWorker.register(document.body.dataset.sw, { scope: '/' }).catch(() => {});
  }
  if (window.indexedDB) T.flushQueue();
})();
