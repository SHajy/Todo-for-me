/* Web push: subscribe/unsubscribe this device (buttons live on /push/). */
(() => {
  const b64ToBytes = s => {
    const pad = '='.repeat((4 - s.length % 4) % 4);
    const raw = atob((s + pad).replace(/-/g, '+').replace(/_/g, '/'));
    return Uint8Array.from(raw, c => c.charCodeAt(0));
  };
  const toB64 = buf => btoa(String.fromCharCode(...new Uint8Array(buf)))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');

  const enable = async box => {
    const msg = k => box.dataset['msg' + k] || '';
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) return T.toast(msg('Unsupported'), { error: true });
    if (await Notification.requestPermission() !== 'granted') return T.toast(msg('Denied'), { error: true });
    try {
      const reg = await navigator.serviceWorker.ready;
      const sub = (await reg.pushManager.getSubscription()) || await reg.pushManager.subscribe({
        userVisibleOnly: true, applicationServerKey: b64ToBytes(box.dataset.key) });
      const r = await T.post(box.dataset.subscribe, {
        endpoint: sub.endpoint, p256dh: toB64(sub.getKey('p256dh')), auth: toB64(sub.getKey('auth')) });
      if (!r.ok) throw new Error('subscribe');
      T.toast(msg('On')); location.reload();
    } catch (e) { T.toast(msg('Error'), { error: true }); }
  };

  const disable = async box => {
    try {
      const reg = await navigator.serviceWorker.ready;
      const sub = await reg.pushManager.getSubscription();
      if (sub) { await T.post(box.dataset.unsubscribe, { endpoint: sub.endpoint }); await sub.unsubscribe(); }
      T.toast(box.dataset.msgOff); location.reload();
    } catch (e) { T.toast(box.dataset.msgError, { error: true }); }
  };

  document.addEventListener('click', e => {
    const box = T.$('#push-box');
    if (!box) return;
    if (e.target.closest('[data-push-enable]')) enable(box);
    else if (e.target.closest('[data-push-disable]')) disable(box);
  });
})();
