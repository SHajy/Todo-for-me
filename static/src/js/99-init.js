/* Boot: flash messages -> toasts, theme state. */
document.addEventListener('DOMContentLoaded', () => {
  T.$$('#flash li').forEach(li => T.toast(li.textContent, { error: li.dataset.level === 'error' }));
});
document.addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.target.closest('input,textarea,select,button,a,dialog') && e.target.matches('.card-task, .cal-item')) {
    const a = e.target.querySelector('[data-open-detail]'); if (a) a.click();
  }
});
