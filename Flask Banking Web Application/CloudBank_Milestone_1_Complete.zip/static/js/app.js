// Small progressive enhancement: ask for confirmation before leaving a form with user-entered values.
document.addEventListener('submit', function (event) {
  const form = event.target;
  if (!form.matches('[data-confirm]')) return;
  if (!window.confirm(form.getAttribute('data-confirm'))) event.preventDefault();
});
