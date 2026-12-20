/* Toasts with a 5 s countdown bar and optional undo. */
T.toast = (message, opts = {}) => {
  const box = document.getElementById('toasts');
  if (!box) return;
  const ms = opts.ms || 5000;
  const el = document.createElement('div');
  el.className = 'toast' + (opts.error ? ' is-error' : '');
  const msg = document.createElement('span');
  msg.className = 'toast-msg'; msg.textContent = message; el.appendChild(msg);
  let timer;
  const close = () => {
    clearTimeout(timer); el.classList.add('is-out');
    setTimeout(() => el.remove(), 220);
  };
  if (opts.undo) {
    const btn = document.createElement('button');
    btn.type = 'button'; btn.className = 'toast-btn'; btn.textContent = opts.undo.label || T.t('undo');
    btn.addEventListener('click', async () => {
      close();
      try {
        const r = await T.post(opts.undo.url, opts.undo.data);
        if (r.ok) T.announce(r.json.message || ''); else T.toast(r.json.message || T.t('error'), { error: true });
      } catch (e) { T.toast(T.t('offline'), { error: true }); }
      T.changed();
    });
    el.appendChild(btn);
  }
  const bar = document.createElement('span');
  bar.className = 'toast-bar'; bar.style.setProperty('--ms', ms + 'ms'); bar.setAttribute('aria-hidden', 'true');
  el.appendChild(bar);
  el.addEventListener('mouseenter', () => { bar.style.animationPlayState = 'paused'; clearTimeout(timer); });
  el.addEventListener('mouseleave', () => { bar.style.animationPlayState = 'running'; timer = setTimeout(close, 1200); });
  box.appendChild(el);
  while (box.children.length > 3) box.firstChild.remove();
  timer = setTimeout(close, ms);
  return el;
};
document.addEventListener('todo:toast', e => T.toast((e.detail && e.detail.message) || ''));
