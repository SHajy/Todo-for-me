/* Dashboard: pointer + keyboard reordering, size change, saved layouts, mini focus timer. */
(() => {
  const root = document.getElementById('dash');
  if (!root) return;
  const grid = document.getElementById('dash-grid');
  const ds = root.dataset;
  let layoutId = ds.layoutId || '';
  let timer = null;

  const items = () => T.$$('[data-widget]', grid).map(w => ({ key: w.dataset.key, size: w.dataset.size }));
  const send = async (body) => {
    const res = await fetch(ds.saveUrl, {
      method: 'POST', credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': T.csrf(), 'Accept': 'application/json' },
      body: JSON.stringify(body),
    });
    let json = {};
    try { json = await res.json(); } catch (e) { /* ignore */ }
    return { ok: res.ok && json.ok !== false, json };
  };
  const save = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const r = await send({ items: items(), layout_id: layoutId || undefined });
        if (r.ok) layoutId = String(r.json.layout_id); else T.toast(r.json.message || T.t('error'), { error: true });
      } catch (e) { T.toast(T.t('offline'), { error: true }); }
    }, 350);
  };

  /* ---- reorder: keyboard (arrows on the handle) ---- */
  const move = (w, dir) => {
    const sib = dir < 0 ? w.previousElementSibling : w.nextElementSibling;
    if (!sib) return false;
    if (dir < 0) grid.insertBefore(w, sib); else grid.insertBefore(sib, w);
    return true;
  };
  grid.addEventListener('keydown', e => {
    const handle = e.target.closest('[data-handle]');
    if (!handle) return;
    const w = handle.closest('[data-widget]');
    const dir = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1 }[e.key];
    if (!dir) return;
    e.preventDefault();
    if (move(w, dir)) {
      handle.focus();
      T.announce(ds.msgMoved + ': ' + w.querySelector('h2').textContent + ' (' + (T.$$('[data-widget]', grid).indexOf(w) + 1) + ')');
      save();
    }
  });

  /* ---- reorder: Pointer Events ---- */
  let drag = null;
  grid.addEventListener('pointerdown', e => {
    const handle = e.target.closest('[data-handle]');
    if (!handle || e.button > 0) return;
    const w = handle.closest('[data-widget]');
    drag = { w, id: e.pointerId, handle };
    handle.setPointerCapture(e.pointerId);
    w.classList.add('is-dragging');
  });
  grid.addEventListener('pointermove', e => {
    if (!drag || e.pointerId !== drag.id) return;
    const over = T.$$('[data-widget]', grid).find(o => {
      if (o === drag.w) return false;
      const r = o.getBoundingClientRect();
      return e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top && e.clientY <= r.bottom;
    });
    if (!over) return;
    const after = drag.w.compareDocumentPosition(over) & Node.DOCUMENT_POSITION_FOLLOWING;
    if (after) grid.insertBefore(drag.w, over.nextElementSibling); else grid.insertBefore(drag.w, over);
  });
  const endDrag = e => {
    if (!drag || e.pointerId !== drag.id) return;
    drag.w.classList.remove('is-dragging');
    try { drag.handle.releasePointerCapture(e.pointerId); } catch (err) { /* already released */ }
    drag = null;
    save();
  };
  grid.addEventListener('pointerup', endDrag);
  grid.addEventListener('pointercancel', endDrag);

  /* ---- size / remove ---- */
  grid.addEventListener('click', async e => {
    const sz = e.target.closest('[data-set-size]');
    if (sz) {
      const w = sz.closest('[data-widget]');
      w.dataset.size = sz.dataset.setSize;
      w.className = w.className.replace(/widget-[sml]\b/, 'widget-' + sz.dataset.setSize);
      T.$$('[data-set-size]', w).forEach(b => {
        const on = b === sz; b.classList.toggle('is-on', on); b.setAttribute('aria-pressed', on ? 'true' : 'false');
      });
      save();
      return;
    }
    if (e.target.closest('[data-remove-widget]')) {
      e.target.closest('[data-widget]').remove();
      clearTimeout(timer);
      try { const r = await send({ items: items(), layout_id: layoutId || undefined }); if (r.ok) location.reload(); } catch (err) { T.toast(T.t('offline'), { error: true }); }
    }
  });

  /* ---- toolbar: switch / add widget / save as / default / delete ---- */
  root.addEventListener('change', async e => {
    const sw = e.target.closest('[data-dash-layout]');
    if (sw) { location.href = sw.selectedOptions[0].dataset.url; return; }
    const add = e.target.closest('[data-dash-add]');
    if (add && add.value) {
      const list = items(); list.push({ key: add.value, size: 'm' });
      const r = await send({ items: list, layout_id: layoutId || undefined });
      if (r.ok) location.reload();
    }
  });
  root.addEventListener('submit', async e => {
    const f = e.target.closest('[data-dash-saveas]');
    if (!f) return;
    e.preventDefault();
    const name = f.elements.name.value.trim();
    if (!name) { T.toast(ds.msgName, { error: true }); return; }
    const r = await send({ items: items(), name });
    if (r.ok) location.href = ds.urlBase + '?layout=' + r.json.layout_id; else T.toast(r.json.message || T.t('error'), { error: true });
  });
  root.addEventListener('click', async e => {
    const btn = e.target.closest('[data-dash-default],[data-dash-delete]');
    if (!btn) return;
    const url = btn.dataset.dashDefault || btn.dataset.dashDelete;
    const r = await T.post(url, {});
    if (r.ok) location.href = btn.dataset.dashDelete ? ds.urlBase : location.href; else T.toast(r.json.message || T.t('error'), { error: true });
  });

  /* ---- mini focus timer (client only) ---- */
  T.$$('[data-mini-focus]').forEach(box => {
    const clock = T.$('[data-mini-clock]', box), toggle = T.$('[data-mini-toggle]', box);
    const total = parseInt(box.dataset.seconds, 10) || 1500;
    let left = total, tick = null;
    const draw = () => { clock.textContent = String(Math.floor(left / 60)).padStart(2, '0') + ':' + String(left % 60).padStart(2, '0'); };
    const stop = () => { clearInterval(tick); tick = null; toggle.textContent = toggle.dataset.labelStart; };
    toggle.addEventListener('click', () => {
      if (tick) { stop(); return; }
      toggle.textContent = toggle.dataset.labelPause;
      tick = setInterval(() => {
        left -= 1; draw();
        if (left <= 0) { stop(); left = total; draw(); T.toast(ds.msgFocusDone); }
      }, 1000);
    });
    T.$('[data-mini-reset]', box).addEventListener('click', () => { stop(); left = total; draw(); });
    draw();
  });
})();
