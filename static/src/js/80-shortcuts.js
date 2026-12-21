/* Keyboard shortcuts. The key map comes from apps/core/shortcuts.py through #app-data. */
(() => {
  const ROW = '.task[data-task-id], .card-task, .cal-item';
  let selectedId = null, pending = null, pendingTimer = null;

  const rows = () => T.$$(ROW, document.getElementById('content-region') || document).filter(r => r.offsetParent !== null);
  const selectedRow = () => rows().find(r => r.dataset.taskId === String(selectedId));

  T.select = (id, quiet) => {
    selectedId = id;
    rows().forEach(r => r.classList.toggle('is-selected', r.dataset.taskId === String(id)));
    const r = selectedRow();
    if (r && !quiet) r.scrollIntoView({ block: 'nearest' });
  };
  const move = step => {
    const list = rows(); if (!list.length) return;
    const i = list.findIndex(r => r.dataset.taskId === String(selectedId));
    const next = list[Math.max(0, Math.min(list.length - 1, i < 0 ? (step > 0 ? 0 : list.length - 1) : i + step))];
    T.select(next.dataset.taskId);
  };
  document.addEventListener('htmx:afterSettle', () => { if (selectedId) T.select(selectedId, true); });

  const handlers = {
    quickadd: () => T.openQuickAdd(''),
    palette: () => T.openPalette(),
    help: () => T.openDialog('help-dialog'),
    next: () => move(1), prev: () => move(-1),
    complete: () => T.rowAction('complete', selectedRow()),
    delete: () => T.rowAction('delete', selectedRow()),
    snooze: () => T.rowAction('snooze', selectedRow()),
    open: () => { const r = selectedRow(); const a = r && T.$('[data-open-detail]', r); if (a) a.click(); },
    edit: () => { handlers.open(); setTimeout(() => { const t = T.$('#detail-panel .detail-title'); if (t) t.focus(); }, 350); },
    escape: () => { if (T.isDragging && T.isDragging()) return; T.closeDetail(); T.select(null); },
  };
  const run = action => {
    if (action.startsWith('nav:')) {
      const name = action.slice(4);
      const box = T.$('.topbar-search input');
      if (name === 'search' && box && box.offsetParent !== null) { box.focus(); return; }
      location.href = name === 'search' ? T.data.urls.search : T.data.nav[name];
    } else if (handlers[action]) handlers[action]();
  };

  const norm = e => {
    const k = e.key.length === 1 ? e.key : e.key;
    return (e.ctrlKey || e.metaKey) ? 'mod+' + k.toLowerCase() : k;
  };
  const typing = el => el && (['INPUT', 'TEXTAREA', 'SELECT'].includes(el.tagName) || el.isContentEditable);

  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || e.altKey || (T.isDragging && T.isDragging())) return;
    const key = norm(e);
    const defs = T.data.shortcuts || [];
    if (key === 'mod+k') { e.preventDefault(); T.openPalette(); return; }
    if (typing(e.target) || T.anyDialogOpen() || e.ctrlKey || e.metaKey) return;
    if (key === 'Enter' && e.target.closest && e.target.closest('a,button,summary')) return;
    if (pending) {
      const hit = defs.find(d => d.keys.length === 2 && d.keys[0] === pending && d.keys[1] === key.toLowerCase());
      pending = null; clearTimeout(pendingTimer);
      if (hit) { e.preventDefault(); run(hit.action); }
      return;
    }
    if (defs.some(d => d.keys.length === 2 && d.keys[0] === key)) {
      pending = key; pendingTimer = setTimeout(() => { pending = null; }, 1200); return;
    }
    const hit = defs.find(d => d.keys.length === 1 && d.keys[0] === (key.length === 1 && key !== key.toLowerCase() && key !== '?' ? key.toLowerCase() : key));
    if (hit && hit.action !== 'palette') { e.preventDefault(); run(hit.action); }
  });
  /* Enter/Delete etc. on a focused row */
})();
