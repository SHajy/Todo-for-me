/* Quick add: 3-second capture, live preview (htmx), offline queue, voice input. */
T.openQuickAdd = (prefill = '') => {
  const dlg = T.openDialog('quickadd-dialog'); if (!dlg) return;
  const input = T.$('#qa-text'), cid = T.$('#qa-client-id');
  cid.value = T.uuid(); input.value = prefill;
  T.$('#qa-preview').innerHTML = '';
  setTimeout(() => { input.focus(); input.setSelectionRange(prefill.length, prefill.length); }, 30);
  if (prefill && window.htmx) window.htmx.trigger(input, 'input');
};

document.addEventListener('submit', async e => {
  if (e.target.id !== 'quickadd-form') return;
  e.preventDefault();
  const form = e.target, text = form.text.value.trim();
  if (!text) { T.toast(T.t('empty_text'), { error: true }); return; }
  const payload = { text, client_id: form.client_id.value };
  try {
    const r = await T.post(form.action, payload);
    if (!r.ok) { T.toast(r.json.message || T.t('error'), { error: true }); return; }
    form.closest('dialog').close();
    T.toast(r.json.message, { undo: r.json.created && r.json.undo ? T.undoFor(r.json.task_id, r.json.undo) : null });
    T.announce(r.json.message); T.changed();
  } catch (err) {
    await T.queueAdd(payload);
    form.closest('dialog').close();
    T.toast(T.t('queued'));
  }
});

/* Voice input (Web Speech API; needs https or localhost). */
(() => {
  const btn = document.getElementById('qa-voice');
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!btn || !SR || !window.isSecureContext) return;
  btn.hidden = false;
  const langs = { tr: 'tr-TR', en: 'en-US', ru: 'ru-RU' };
  let rec = null;
  btn.addEventListener('click', () => {
    if (rec) { rec.stop(); return; }
    rec = new SR(); rec.lang = langs[document.documentElement.lang] || 'tr-TR'; rec.interimResults = true;
    const input = T.$('#qa-text');
    rec.onstart = () => { btn.setAttribute('aria-pressed', 'true'); T.announce(T.t('voice_listening')); };
    rec.onresult = ev => {
      input.value = Array.from(ev.results).map(r => r[0].transcript).join(' ');
      if (window.htmx) window.htmx.trigger(input, 'input');
    };
    rec.onend = () => { btn.setAttribute('aria-pressed', 'false'); rec = null; input.focus(); };
    rec.onerror = () => { T.toast(T.t('voice_unsupported'), { error: true }); };
    rec.start();
  });
})();
