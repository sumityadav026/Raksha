/**
 * Raksha DOM Password Field Guard
 * Detects input[type="password"] via DOM inspection only.
 * Never reads, logs, or transmits password field values.
 */
(function () {
  function scanPasswordFields() {
    const pwInputs = document.querySelectorAll('input[type="password"]');
    pwInputs.forEach((input) => {
      if (input.dataset.rakshaPwChecked) return;
      input.dataset.rakshaPwChecked = '1';

      if (window.location.protocol !== 'https:' && window.location.hostname !== '127.0.0.1' && window.location.hostname !== 'localhost') {
        input.title = 'Raksha Warning: Password field on non-HTTPS page';
      }
    });
    return pwInputs.length;
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', scanPasswordFields);
  } else {
    scanPasswordFields();
  }

  const observer = new MutationObserver(() => scanPasswordFields());
  if (document.body) {
    observer.observe(document.body, { childList: true, subtree: true });
  }
})();
