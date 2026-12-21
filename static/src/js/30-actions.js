/* Task actions: complete / delete / snooze / restore ... with animation, toast and undo. */
const DONE_MS = 420;

T.undoFor = (id, undo) => undo && (undo.url ? { label: undo.label, url: undo.url, data: {} } : {
  label: undo.label, url: T.url('task_action', id, undo.action), data: undo.to !== undefined ? { to: undo.to } : {},
});

T.runAction = async (action, id, row, extra) => {
  const leaving = ['complete', 'delete', 'snooze'].includes(action) && row && !row.classList.contains('is-done');
  if (leaving && action === 'complete') row.classList.add('is-completing');
  else if (leaving) { row.style.setProperty('--h', row.offsetHeight + 'px'); row.classList.add('is-leaving'); }
  const t0 = Date.now();
  let r;
  try {
    r = await T.post(T.url('task_action', id, action), Object.assign({ due: row ? row.dataset.due || '' : '' }, extra));
  } catch (e) {
    if (row) row.classList.remove('is-completing', 'is-leaving');
    T.toast(T.t('offline'), { error: true });
    return false;
  }
  if (!r.ok) {
    if (row) row.classList.remove('is-completing', 'is-leaving');
    T.toast(r.json.message || T.t('error'), { error: true });
    if (r.json.reload) T.changed();
    return false;
  }
  const wait = leaving ? Math.max(0, DONE_MS - (Date.now() - t0)) : 0;
  setTimeout(() => {
    if (leaving && row) {
      if (action === 'complete') { row.style.setProperty('--h', row.offsetHeight + 'px'); row.classList.add('is-leaving'); }
      setTimeout(() => { row.remove(); T.changed(); }, 380);
    } else { T.changed(); }
  }, wait);
  if (action === 'delete') T.clearDetail(id);
  T.toast(r.json.message, { undo: T.undoFor(id, r.json.undo) });
  T.announce(r.json.message);
  return true;
};

T.rowAction = (action, row) => {
  if (!row) return;
  const id = row.dataset.taskId;
  if (action === 'complete' && row.classList.contains('is-done')) return T.runAction('uncomplete', id, row);
  return T.runAction(action, id, row);
};

document.addEventListener('click', async e => {
  const act = e.target.closest('[data-action]');
  if (act) {
    e.preventDefault();
    const row = act.closest('[data-task-id]');
    const id = act.dataset.id;
    if (act.dataset.action === 'complete' && row) T.rowAction('complete', row);
    else T.runAction(act.dataset.action, id, row);
    return;
  }
  const all = e.target.closest('[data-move-all]');
  if (all) {
    for (const id of all.dataset.moveAll.split(',')) await T.post(T.url('task_action', id, 'setdue'), { to: T.data.today });
    T.toast(T.t('moved_today')); T.changed();
    return;
  }
  const ui = e.target.closest('[data-action-ui]');
  if (ui) { T.uiAction(ui.dataset.actionUi, ui.dataset); return; }
  const open = e.target.closest('[data-open-dialog]');
  if (open) { T.openDialog(open.dataset.openDialog); return; }
  if (e.target.closest('[data-close-dialog]')) { const d = e.target.closest('dialog'); if (d) d.close(); return; }
  if (e.target.closest('[data-close-detail]')) { T.closeDetail(); return; }
  const dlg = e.target.closest('dialog');
  if (dlg && e.target === dlg) dlg.close(); /* click on backdrop */
});

T.uiAction = (name, ds = {}) => {
  if (name === 'quickadd') T.openQuickAdd(ds.prefill || '');
  else if (name === 'palette') T.openPalette();
  else if (name === 'theme') T.toggleTheme();
  else if (name === 'help') T.openDialog('help-dialog');
};

/* Detail panel: bottom sheet below 1024px, side column above. */
T.openDetail = () => {
  const panel = document.getElementById('detail-panel');
  panel.classList.add('is-open');
  const scrim = T.$('.detail-scrim'); if (scrim) scrim.classList.add('is-open');
};
T.clearDetail = id => {
  const panel = document.getElementById('detail-panel');
  const tpl = document.getElementById('detail-empty-tpl');
  if (panel && tpl && T.$('[data-task-id="' + id + '"]', panel)) { panel.innerHTML = tpl.innerHTML; T.closeDetail(); }
};
T.closeDetail = () => {
  const panel = document.getElementById('detail-panel');
  panel.classList.remove('is-open');
  const scrim = T.$('.detail-scrim'); if (scrim) scrim.classList.remove('is-open');
};
document.addEventListener('htmx:afterSwap', e => {
  if (e.target && e.target.id === 'detail-panel') {
    T.openDetail();
    const form = T.$('[data-task-id]', e.target);
    if (form) T.select(form.dataset.taskId, true);
  }
});
document.addEventListener('todo:changed', () => T.refreshCounts());
