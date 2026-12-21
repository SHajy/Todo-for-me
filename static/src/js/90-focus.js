/* Focus mode: 25 min work / 5 min break. Elapsed work time is saved to the task. */
(() => {
  const root = document.getElementById('focus-root');
  if (!root) return;
  const WORK = 25 * 60, BREAK = 5 * 60;
  const clock = T.$('#focus-clock'), phaseEl = T.$('#focus-phase'), arc = T.$('#focus-arc');
  const toggle = T.$('#focus-toggle'), ring = T.$('.focus-ring');
  let phase = 'work', total = WORK, remaining = WORK, running = false, endsAt = 0, startedAt = 0, tick = null;

  const fmt = s => String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(s % 60).padStart(2, '0');
  const paint = () => {
    clock.textContent = fmt(Math.max(0, Math.ceil(remaining)));
    arc.style.setProperty('--off', String(100 - (remaining / total) * 100));
    phaseEl.textContent = T.t(phase === 'work' ? 'focus_work' : 'focus_break');
    ring.classList.toggle('is-break', phase === 'break');
    document.title = (running ? fmt(Math.ceil(remaining)) + ' · ' : '') + 'Todo';
    toggle.querySelector('span').textContent = running ? toggle.dataset.pause : toggle.dataset.start;
    toggle.querySelector('use').setAttribute('href', running ? '#i-pause' : '#i-play');
  };
  toggle.dataset.start = toggle.querySelector('span').textContent;
  toggle.dataset.pause = T.$('#focus-pause-label') ? T.$('#focus-pause-label').textContent : toggle.dataset.start;

  async function save() {
    if (phase !== 'work' || !startedAt || !root.dataset.saveUrl) { startedAt = 0; return; }
    const secs = Math.round((Date.now() - startedAt) / 1000); startedAt = 0;
    if (secs < 5) return;
    try { const r = await T.post(root.dataset.saveUrl, { seconds: secs }); if (r.ok) T.toast(T.t('focus_saved')); } catch (e) { /* offline */ }
  }
  function loop() {
    remaining = (endsAt - Date.now()) / 1000;
    if (remaining <= 0) { complete(); return; }
    paint();
  }
  function start() { running = true; endsAt = Date.now() + remaining * 1000; if (phase === 'work') startedAt = Date.now(); tick = setInterval(loop, 250); paint(); }
  function pause() { running = false; clearInterval(tick); save(); paint(); }
  function switchPhase(next) {
    pause(); phase = next; total = remaining = next === 'work' ? WORK : BREAK; paint();
  }
  async function complete() {
    pause();
    T.announce(T.t('focus_done')); T.toast(T.t('focus_done'));
    if (navigator.vibrate) navigator.vibrate([200, 100, 200]);
    switchPhase(phase === 'work' ? 'break' : 'work'); start();
  }
  toggle.addEventListener('click', () => (running ? pause() : start()));
  T.$('#focus-reset').addEventListener('click', () => { pause(); remaining = total; paint(); });
  T.$('#focus-skip').addEventListener('click', () => { switchPhase(phase === 'work' ? 'break' : 'work'); });
  addEventListener('pagehide', () => { if (running && phase === 'work' && startedAt && root.dataset.saveUrl) {
    fetch(root.dataset.saveUrl, { method: 'POST', keepalive: true, credentials: 'same-origin',
      headers: { 'X-CSRFToken': T.csrf(), 'Content-Type': 'application/x-www-form-urlencoded' },
      body: 'seconds=' + Math.round((Date.now() - startedAt) / 1000) }); } });
  paint();
})();
