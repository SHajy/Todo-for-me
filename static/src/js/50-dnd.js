/* Hand-written drag & drop with Pointer Events + keyboard alternative + aria-live announcements.
   Cards: [data-drag-id][data-drag-label]. Zones: [data-drop] with data-drop-action/-field/-value/-label.
   Zones and cards must share a [data-dnd-group] ancestor. */
(() => {
  let drag = null;   // pointer drag state
  let kbd = null;    // keyboard drag state
  let suppressClick = false;
  T.isDragging = () => !!(drag || kbd);

  const zoneOf = el => el && el.closest('[data-drop]');
  const groupOf = el => el.closest('[data-dnd-group]');
  const zonesIn = group => T.$$('[data-drop]', group);
  const listOf = zone => T.$('[data-drop-list]', zone) || zone;
  const label = z => z.dataset.dropLabel || '';

  const clearOver = group => T.$$('.is-over', group).forEach(z => z.classList.remove('is-over'));

  async function commit(card, zone, origin) {
    const id = card.dataset.dragId;
    const body = {}; body[zone.dataset.dropField] = zone.dataset.dropValue;
    const home = { parent: card.parentNode, next: card.nextSibling };
    listOf(zone).appendChild(card);
    T.announce(T.fmt(T.t('dnd_drop'), { item: card.dataset.dragLabel, target: label(zone) }));
    try {
      const r = await T.post(T.url('task_action', id, zone.dataset.dropAction), body);
      if (!r.ok) throw new Error(r.json.message || '');
      T.toast(r.json.message || '');
    } catch (err) {
      home.parent.insertBefore(card, home.next);
      T.toast((err && err.message) || T.t('error'), { error: true });
    }
    T.changed();
  }

  document.addEventListener('pointerdown', e => {
    if (e.button > 0 || !e.isPrimary) return;
    const card = e.target.closest('[data-drag-id]');
    if (!card || !groupOf(card)) return;
    drag = { card, id: e.pointerId, x: e.clientX, y: e.clientY, active: false, touch: e.pointerType !== 'mouse',
             origin: zoneOf(card), ghost: null, over: null, timer: null };
    if (drag.touch) drag.timer = setTimeout(() => { if (drag && !drag.active) start(e.clientX, e.clientY); }, 260);
  });

  function start(x, y) {
    drag.active = true;
    const r = drag.card.getBoundingClientRect();
    drag.dx = x - r.left; drag.dy = y - r.top;
    const g = drag.card.cloneNode(true);
    g.removeAttribute('id'); g.classList.add('drag-ghost'); g.style.width = r.width + 'px';
    document.body.appendChild(g); drag.ghost = g;
    drag.card.classList.add('is-dragging');
    if (navigator.vibrate) navigator.vibrate(12);
    T.announce(T.fmt(T.t('dnd_pick'), { item: drag.card.dataset.dragLabel }));
    place(x, y);
  }

  function place(x, y) {
    drag.ghost.style.left = (x - drag.dx) + 'px'; drag.ghost.style.top = (y - drag.dy) + 'px';
    const group = groupOf(drag.card);
    let zone = null;
    for (const el of document.elementsFromPoint(x, y)) {
      const z = zoneOf(el);
      if (z && group.contains(z)) { zone = z; break; }
    }
    if (zone !== drag.over) {
      clearOver(group);
      if (zone) { zone.classList.add('is-over'); T.announce(T.fmt(T.t('dnd_over'), { target: label(zone) })); }
      drag.over = zone;
    }
    if (y < 70) window.scrollBy(0, -14); else if (y > innerHeight - 70) window.scrollBy(0, 14);
  }

  document.addEventListener('pointermove', e => {
    if (!drag || e.pointerId !== drag.id) return;
    if (!drag.active) {
      const moved = Math.hypot(e.clientX - drag.x, e.clientY - drag.y);
      if (drag.touch) { if (moved > 8) { clearTimeout(drag.timer); drag = null; } return; }
      if (moved < 6) return;
      start(e.clientX, e.clientY);
    }
    place(e.clientX, e.clientY);
  });
  document.addEventListener('touchmove', e => { if (drag && drag.active && e.cancelable) e.preventDefault(); }, { passive: false });

  const finish = (e, cancelled) => {
    if (!drag || e.pointerId !== drag.id) return;
    const d = drag; drag = null; clearTimeout(d.timer);
    if (!d.active) return;
    suppressClick = true; setTimeout(() => { suppressClick = false; }, 150);
    d.ghost.remove(); d.card.classList.remove('is-dragging');
    clearOver(groupOf(d.card));
    if (cancelled || !d.over || d.over === d.origin) { if (cancelled) T.announce(T.t('dnd_cancel')); return; }
    commit(d.card, d.over, d.origin);
  };
  document.addEventListener('pointerup', e => finish(e, false));
  document.addEventListener('pointercancel', e => finish(e, true));
  document.addEventListener('click', e => { if (suppressClick) { e.preventDefault(); e.stopPropagation(); } }, true);
  document.addEventListener('dragstart', e => { if (e.target.closest && e.target.closest('[data-drag-id]')) e.preventDefault(); });

  /* ---- keyboard: Space grabs, arrows choose zone, Enter drops, Esc cancels ---- */
  document.addEventListener('keydown', e => {
    if (kbd) {
      const k = e.key;
      if (['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp', 'Enter', 'Escape', ' '].includes(k)) {
        e.preventDefault(); e.stopPropagation();
      } else return;
      if (k === 'Escape') { endKbd(); T.announce(T.t('dnd_cancel')); return; }
      if (k === 'Enter' || k === ' ') {
        const { card, zones, index, origin } = kbd; const zone = zones[index]; endKbd();
        if (zone && zone !== origin) commit(card, zone, origin);
        return;
      }
      const step = (k === 'ArrowRight' || k === 'ArrowDown') ? 1 : -1;
      kbd.index = (kbd.index + step + kbd.zones.length) % kbd.zones.length;
      T.$$('.is-over', kbd.group).forEach(z => z.classList.remove('is-over'));
      const z = kbd.zones[kbd.index]; z.classList.add('is-over');
      z.scrollIntoView({ block: 'nearest' });
      T.announce(T.fmt(T.t('dnd_over'), { target: label(z) }));
      return;
    }
    const card = e.target.closest && e.target.closest('[data-drag-id]');
    if (card && e.target === card && e.key === ' ' && !e.ctrlKey && !e.metaKey) {
      e.preventDefault();
      const group = groupOf(card); if (!group) return;
      const zones = zonesIn(group), origin = zoneOf(card);
      kbd = { card, group, zones, origin, index: Math.max(0, zones.indexOf(origin)) };
      card.classList.add('is-kbd-grabbed');
      T.announce(T.fmt(T.t('dnd_pick'), { item: card.dataset.dragLabel }));
    }
  }, true);
  function endKbd() {
    if (!kbd) return;
    kbd.card.classList.remove('is-kbd-grabbed');
    T.$$('.is-over', kbd.group).forEach(z => z.classList.remove('is-over'));
    kbd.card.focus(); kbd = null;
  }
})();
