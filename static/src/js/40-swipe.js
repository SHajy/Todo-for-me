/* Swipe right = complete, swipe left = snooze to tomorrow (Pointer Events, touch/pen only). */
(() => {
  const TRIGGER = 84, MAX = 150;
  let s = null, justSwiped = false;
  document.addEventListener('pointerdown', e => {
    if (e.pointerType === 'mouse' || !e.isPrimary) return;
    const row = e.target.closest('.task[data-swipe]');
    if (!row) return;
    s = { row, id: e.pointerId, x: e.clientX, y: e.clientY, dx: 0, mode: 'idle' };
  });
  document.addEventListener('pointermove', e => {
    if (!s || e.pointerId !== s.id) return;
    const dx = e.clientX - s.x, dy = e.clientY - s.y;
    if (s.mode === 'idle') {
      if (Math.abs(dx) > 10 && Math.abs(dx) > Math.abs(dy) * 1.5) {
        s.mode = 'swipe'; s.row.classList.add('is-swiping');
        try { s.row.setPointerCapture(e.pointerId); } catch (err) { /* ignore */ }
      } else if (Math.abs(dy) > 10) { s = null; return; }
      else return;
    }
    s.dx = Math.max(-MAX, Math.min(MAX, dx));
    s.row.style.setProperty('--dx', s.dx + 'px');
    s.row.classList.toggle('swipe-right', s.dx > 12);
    s.row.classList.toggle('swipe-left', s.dx < -12);
  });
  const end = e => {
    if (!s || (e.pointerId !== undefined && e.pointerId !== s.id)) return;
    const { row, dx, mode } = s; s = null;
    if (mode !== 'swipe') return;
    justSwiped = true; setTimeout(() => { justSwiped = false; }, 120);
    row.classList.remove('is-swiping', 'swipe-right', 'swipe-left');
    row.style.removeProperty('--dx');
    if (e.type === 'pointercancel') return;
    if (dx >= TRIGGER) T.rowAction('complete', row);
    else if (dx <= -TRIGGER) T.rowAction('snooze', row);
  };
  document.addEventListener('pointerup', end);
  document.addEventListener('pointercancel', end);
  document.addEventListener('click', e => { if (justSwiped) { e.preventDefault(); e.stopPropagation(); } }, true);
})();
