/* Meetings: markdown live preview, attachment drag-drop / paste / picker. No inline scripts (CSP). */
(() => {
  const root = T.$('[data-meeting]');
  const debounce = (fn, ms) => { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), ms); }; };

  /* live preview of a markdown textarea: server renders + sanitises (same renderer as notes) */
  const wirePreview = ta => {
    const target = T.$(ta.dataset.mdPreview);
    if (!target) return;
    const run = debounce(async () => {
      try {
        const res = await fetch(ta.dataset.mdUrl, {
          method: 'POST', credentials: 'same-origin',
          headers: { 'X-CSRFToken': T.csrf(), 'X-Requested-With': 'fetch' },
          body: new URLSearchParams({ text: ta.value }),
        });
        if (res.ok) target.innerHTML = await res.text();
      } catch (e) { /* offline: keep last preview */ }
    }, 350);
    ta.addEventListener('input', run);
    run();
  };

  const refreshAttachments = () => {
    if (window.htmx) {
      window.htmx.ajax('GET', location.pathname, { target: '#att-grid', select: '#att-grid', swap: 'outerHTML' });
    }
    const list = T.$('#rec-list');
    if (list && list.dataset.panelUrl && window.htmx) {
      window.htmx.ajax('GET', list.dataset.panelUrl, { target: '#rec-list', swap: 'outerHTML' });
    }
  };
  T.meetingsRefresh = refreshAttachments;

  const upload = async (zone, files) => {
    const status = T.$('#att-status');
    const say = msg => { if (status) status.textContent = msg; T.announce(msg); };
    let ok = 0;
    for (const f of files) {
      const body = new FormData();
      body.append('file', f, f.name || ('yapistirilan-' + Date.now() + '.png'));
      say(T.fmt(zone.dataset.msgUploading, { name: f.name || '' }));
      try {
        const res = await fetch(zone.dataset.url, {
          method: 'POST', credentials: 'same-origin', body,
          headers: { 'X-CSRFToken': T.csrf(), 'X-Requested-With': 'fetch' },
        });
        const json = await res.json().catch(() => ({}));
        if (res.ok && json.ok) ok += 1; else say(json.detail || zone.dataset.msgError);
      } catch (e) { say(zone.dataset.msgError); }
    }
    if (ok) { say(T.fmt(zone.dataset.msgDone, { n: ok })); refreshAttachments(); }
  };

  const wireDrop = zone => {
    const input = T.$('input[type=file]', zone);
    ['dragenter', 'dragover'].forEach(ev => zone.addEventListener(ev, e => {
      e.preventDefault(); zone.classList.add('is-over');
    }));
    ['dragleave', 'drop'].forEach(ev => zone.addEventListener(ev, e => {
      e.preventDefault(); zone.classList.remove('is-over');
    }));
    zone.addEventListener('drop', e => { if (e.dataTransfer && e.dataTransfer.files.length) upload(zone, Array.from(e.dataTransfer.files)); });
    if (input) input.addEventListener('change', () => { upload(zone, Array.from(input.files)); input.value = ''; });
    /* paste an image (screenshot) from the clipboard anywhere on the page */
    document.addEventListener('paste', e => {
      const files = Array.from((e.clipboardData && e.clipboardData.files) || []).filter(f => f.type.startsWith('image/'));
      if (files.length) { e.preventDefault(); upload(zone, files); }
    });
  };

  if (!root) return;
  T.$$('textarea[data-md-preview]').forEach(wirePreview);
  T.$$('[data-mtg-drop]').forEach(wireDrop);
})();
