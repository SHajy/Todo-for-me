/* Command palette (Ctrl/Cmd+K): combobox + listbox with aria-activedescendant. */
(() => {
  let items = [], active = 0, timer = null, seq = 0;
  const dlg = () => document.getElementById('palette-dialog');
  const input = () => document.getElementById('pal-input');
  const list = () => document.getElementById('pal-list');

  function render() {
    const ul = list(); ul.innerHTML = '';
    if (!items.length) {
      const li = document.createElement('li'); li.className = 'nav-hint'; li.textContent = T.t('no_results'); ul.appendChild(li);
    }
    items.forEach((it, i) => {
      const li = document.createElement('li');
      li.id = 'pal-opt-' + i; li.setAttribute('role', 'option'); li.className = 'pal-item';
      li.setAttribute('aria-selected', i === active ? 'true' : 'false');
      li.textContent = it.label;
      if (it.kind === 'task') { const s = document.createElement('small'); s.textContent = '↵'; li.appendChild(s); }
      li.addEventListener('click', () => run(it));
      ul.appendChild(li);
    });
    input().setAttribute('aria-activedescendant', items.length ? 'pal-opt-' + active : '');
    const cur = document.getElementById('pal-opt-' + active); if (cur) cur.scrollIntoView({ block: 'nearest' });
  }

  function base(q) {
    const f = T.fold(q.trim());
    const local = (T.data.palette || []).filter(it => !f || T.fold(it.label).includes(f));
    if (q.trim()) local.push({ id: 'search', kind: 'nav', label: T.t('search') + ': ' + q.trim(), url: T.data.urls.search + '?q=' + encodeURIComponent(q.trim()) });
    return local;
  }

  async function update() {
    const q = input().value, mine = ++seq;
    items = base(q); active = 0; render();
    if (q.trim().length < 2) return;
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const r = await fetch(T.data.urls.search_json + '?q=' + encodeURIComponent(q.trim()), { credentials: 'same-origin' });
        if (!r.ok || mine !== seq) return;
        const j = await r.json();
        items = j.items.concat(items); active = 0; render();
      } catch (e) { /* offline */ }
    }, 180);
  }

  function run(it) {
    dlg().close();
    if (it.url) location.href = it.url;
    else if (it.action) T.uiAction(it.action);
  }

  T.openPalette = () => {
    const d = dlg(); if (!d) return;
    if (!d.open) d.showModal();
    input().value = ''; update(); input().focus();
  };

  document.addEventListener('input', e => { if (e.target.id === 'pal-input') update(); });
  document.addEventListener('keydown', e => {
    if (e.target.id !== 'pal-input') return;
    if (e.key === 'ArrowDown') { e.preventDefault(); active = (active + 1) % Math.max(items.length, 1); render(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); active = (active - 1 + items.length) % Math.max(items.length, 1); render(); }
    else if (e.key === 'Enter') { e.preventDefault(); if (items[active]) run(items[active]); }
  });
})();
