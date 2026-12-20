/* Double-submit guard: forms marked data-once disable their buttons after the first submit. */
document.addEventListener('submit', e => {
  const form = e.target.closest('form[data-once]');
  if (!form) return;
  if (form.dataset.sent) { e.preventDefault(); return; }
  form.dataset.sent = '1';
  setTimeout(() => T.$$('button', form).forEach(b => { b.disabled = true; }), 0);
});
