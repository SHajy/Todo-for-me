/* Todo UI core: shared helpers. Modules are concatenated by scripts/build_js.py into static/js/app.js. */
const T = window.Todo = {};
T.$ = (sel, root = document) => root.querySelector(sel);
T.$$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
T.data = (() => {
  const el = document.getElementById('app-data');
  try { return el ? JSON.parse(el.textContent) : {}; } catch (e) { return {}; }
})();
T.t = key => (T.data.i18n && T.data.i18n[key]) || key;
T.fmt = (s, vars) => s.replace(/%\((\w+)\)s/g, (_, k) => (vars[k] === undefined ? '' : vars[k]));
T.url = (name, id, action) => ((T.data.urls || {})[name] || '').replace('/0/', '/' + id + '/').replace('/ACTION/', '/' + action + '/');
T.csrf = () => {
  try { return JSON.parse(document.body.getAttribute('hx-headers'))['X-CSRFToken']; } catch (e) { return ''; }
};
T.uuid = () => (crypto.randomUUID ? crypto.randomUUID()
  : 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, c => {
    const r = Math.random() * 16 | 0; return (c === 'x' ? r : (r & 3 | 8)).toString(16);
  }));
T.fold = s => (s || '').toLocaleLowerCase('tr').replace(/ı/g, 'i').normalize('NFD').replace(/[\u0300-\u036f]/g, '');

/* POST helper -> {ok, status, json}. Throws TypeError on network failure. */
T.post = async (url, data) => {
  const res = await fetch(url, {
    method: 'POST', credentials: 'same-origin',
    headers: { 'X-CSRFToken': T.csrf(), 'X-Requested-With': 'fetch', 'Accept': 'application/json' },
    body: new URLSearchParams(data || {}),
  });
  if (res.redirected && /\/giris\//.test(res.url)) { location.href = res.url; return { ok: false, status: 401, json: {} }; }
  let json = {};
  try { json = await res.json(); } catch (e) { /* non-JSON */ }
  return { ok: res.ok && json.ok !== false, status: res.status, json };
};

T.announce = msg => {
  const live = document.getElementById('sr-live');
  if (!live) return;
  live.textContent = '';
  setTimeout(() => { live.textContent = msg; }, 30);
};

/* Tell the page its data changed: content region and counters refresh. */
T.changed = () => { if (window.htmx) window.htmx.trigger(document.body, 'todo:changed'); T.refreshCounts(); };

T.refreshCounts = async () => {
  try {
    const res = await fetch(T.data.urls.counts, { credentials: 'same-origin', headers: { 'Accept': 'application/json' } });
    if (!res.ok) return;
    const c = await res.json();
    const set = (key, n) => T.$$('[data-count="' + key + '"]').forEach(el => { el.textContent = n || ''; });
    ['inbox', 'today', 'upcoming'].forEach(k => set(k, c[k]));
    T.$$('[data-count="today"]').forEach(el => el.classList.toggle('is-danger', !!c.overdue));
    Object.keys(c.projects || {}).forEach(id => set('p-' + id, c.projects[id]));
  } catch (e) { /* offline: ignore */ }
};

T.openDialog = id => { const d = document.getElementById(id); if (d && !d.open) d.showModal(); return d; };
T.anyDialogOpen = () => !!T.$('dialog[open]');
