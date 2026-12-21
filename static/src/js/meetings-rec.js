/* Meeting recorder: MediaRecorder -> chunked, resumable upload. Needs https or localhost. */
(() => {
  const box = T.$('[data-recorder]');
  if (!box) return;
  const d = box.dataset;
  const el = id => T.$('#' + id, box);
  const say = msg => { el('rec-status').textContent = msg; T.announce(msg); };
  const startBtn = el('rec-start'), stopBtn = el('rec-stop'), pauseBtn = el('rec-pause'), consent = el('rec-consent');
  const timerEl = el('rec-timer');
  const MIMES = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];
  let rec = null, stream = null, uploadId = null, chunks = [], sent = new Set(), index = 0;
  let t0 = 0, elapsed = 0, tick = null, queue = Promise.resolve();

  const supported = !!(window.isSecureContext && navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder);
  if (!supported) { startBtn.disabled = true; consent.disabled = true; say(d.msgUnsupported); return; }
  consent.addEventListener('change', () => { startBtn.disabled = !consent.checked || !!rec; });

  const pickMime = () => MIMES.find(m => MediaRecorder.isTypeSupported(m)) || '';
  const extOf = mime => (/mp4/.test(mime) ? 'm4a' : /ogg/.test(mime) ? 'ogg' : 'webm');
  const fmt = s => String(Math.floor(s / 60)).padStart(2, '0') + ':' + String(Math.floor(s % 60)).padStart(2, '0');
  const clock = () => { timerEl.textContent = fmt(elapsed + (rec && rec.state === 'recording' ? (Date.now() - t0) / 1000 : 0)); };

  const post = async (url, fields, blob) => {
    const body = new FormData();
    Object.keys(fields).forEach(k => body.append(k, fields[k]));
    if (blob) body.append('chunk', blob, 'chunk');
    const res = await fetch(url, { method: 'POST', credentials: 'same-origin', body,
      headers: { 'X-CSRFToken': T.csrf(), 'X-Requested-With': 'fetch' } });
    const json = await res.json().catch(() => ({}));
    if (!res.ok || !json.ok) { const e = new Error(json.detail || 'upload'); e.fatal = res.status >= 400 && res.status < 500 && res.status !== 408 && res.status !== 429; throw e; }
    return json;
  };
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  /* send one chunk; retry with back-off while the network is down (resume) */
  const sendChunk = async (i, attempt = 0) => {
    if (sent.has(i)) return;
    try {
      await post(d.chunkUrl, { upload_id: uploadId, index: i }, chunks[i]);
      sent.add(i);
    } catch (e) {
      if (e.fatal) throw e;
      await sleep(Math.min(30000, 1000 * 2 ** attempt));
      return sendChunk(i, attempt + 1);
    }
  };
  const enqueue = i => { queue = queue.then(() => sendChunk(i)).catch(e => say(e.message)); };

  const start = async () => {
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch (e) { say(d.msgDenied); return; }
    const mime = pickMime();
    rec = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    uploadId = T.uuid(); chunks = []; sent = new Set(); index = 0; elapsed = 0; queue = Promise.resolve();
    rec.addEventListener('dataavailable', e => { if (e.data && e.data.size) { chunks.push(e.data); enqueue(index); index += 1; } });
    rec.addEventListener('stop', finish);
    rec.start(5000);
    t0 = Date.now(); tick = setInterval(clock, 500);
    startBtn.hidden = true; stopBtn.hidden = false; pauseBtn.hidden = false; consent.disabled = true;
    say(d.msgRecording);
  };

  const finish = async () => {
    clearInterval(tick); clock();
    stream.getTracks().forEach(t => t.stop());
    const mime = rec.mimeType || pickMime(); const total = chunks.length;
    const duration = elapsed;
    say(d.msgSaving);
    try {
      await queue;
      /* resume: ask the server what it has and re-send the rest */
      const have = await (await fetch(d.chunkUrl + '?upload_id=' + uploadId, { credentials: 'same-origin' })).json();
      (have.received || []).forEach(i => sent.add(i));
      for (let i = 0; i < total; i += 1) await sendChunk(i);
      await post(d.finishUrl, { upload_id: uploadId, total, duration: duration.toFixed(1),
        name: 'kayit-' + new Date().toISOString().slice(0, 16).replace(/[:T]/g, '-') + '.' + extOf(mime) });
      say(d.msgDone);
      if (T.meetingsRefresh) T.meetingsRefresh();
    } catch (e) { say(e.message || d.msgError); stopBtn.hidden = true; startBtn.hidden = false; }
    rec = null; chunks = []; stopBtn.hidden = true; pauseBtn.hidden = true; startBtn.hidden = false;
    consent.disabled = false; startBtn.disabled = !consent.checked;
  };

  startBtn.addEventListener('click', start);
  stopBtn.addEventListener('click', () => {
    if (!rec) return;
    if (rec.state === 'recording') elapsed += (Date.now() - t0) / 1000;
    rec.stop();
  });
  pauseBtn.addEventListener('click', () => {
    if (!rec) return;
    if (rec.state === 'recording') { elapsed += (Date.now() - t0) / 1000; rec.pause(); pauseBtn.textContent = d.msgResume; say(d.msgPaused); }
    else { t0 = Date.now(); rec.resume(); pauseBtn.textContent = d.msgPause; say(d.msgRecording); }
  });
  window.addEventListener('beforeunload', e => { if (rec && rec.state !== 'inactive') { e.preventDefault(); e.returnValue = ''; } });
})();
