/**
 * Raksha Site Adapters
 * Defines upload mechanism detection, login-form exclusion, and verified DataTransfer replacement
 * for WhatsApp Web, Gmail, Instagram Web, LinkedIn, Telegram Web, and generic pages.
 */
(function () {
  const ADAPTERS = [
    {
      id: 'whatsapp_web',
      name: 'WhatsApp Web',
      matches: (host) => host === 'web.whatsapp.com',
      uploadMechanism: 'Hidden <input type="file" accept="image/*,video/*"> and drag-drop composer',
      dropZoneSelector: '[data-testid="conversation-compose-box-input"], footer, [role="main"]',
      isLoginElement: (el) => Boolean(el.closest('[data-testid="qrcode"]')),
    },
    {
      id: 'gmail',
      name: 'Gmail',
      matches: (host) => host === 'mail.google.com',
      uploadMechanism: 'Compose attachment <input type="file" name="Filedata"> and compose dropzone',
      dropZoneSelector: '[role="dialog"], .M9, [g_editable="true"]',
      isLoginElement: (el) => Boolean(el.closest('form[action*="ServiceLogin"]')),
    },
    {
      id: 'instagram_web',
      name: 'Instagram Web',
      matches: (host) => host.includes('instagram.com'),
      uploadMechanism: 'Create-post <input type="file" accept="image/jpeg,image/png,...">',
      dropZoneSelector: '[role="dialog"], main',
      isLoginElement: (el) => Boolean(el.closest('#loginForm, form[method="post"] input[type="password"]')),
    },
    {
      id: 'linkedin',
      name: 'LinkedIn',
      matches: (host) => host.includes('linkedin.com'),
      uploadMechanism: 'Share/message modal <input type="file">',
      dropZoneSelector: '.share-box-feed-entry__closed-share-box, .msg-form, [role="dialog"]',
      isLoginElement: (el) => Boolean(el.closest('.login__form, form[action*="login"]')),
    },
    {
      id: 'telegram_web',
      name: 'Telegram Web',
      matches: (host) => host === 'web.telegram.org',
      uploadMechanism: 'Attachment menu <input type="file"> and chat drop overlay',
      dropZoneSelector: '.input-message-container, .Composer, #MiddleColumn',
      isLoginElement: (el) => Boolean(el.closest('.auth-form, .Login')),
    },
  ];

  const GENERIC_ADAPTER = {
    id: 'generic',
    name: 'Generic Web Page',
    matches: () => true,
    uploadMechanism: 'Standard HTML <input type="file"> and drop target',
    dropZoneSelector: 'body',
    isLoginElement: (el) => {
      const form = el.closest('form');
      if (!form) return false;
      return Boolean(form.querySelector('input[type="password"]'));
    },
  };

  function getActiveAdapter(hostname = window.location.hostname) {
    return ADAPTERS.find((a) => a.matches(hostname)) || GENERIC_ADAPTER;
  }

  /**
   * Replace an HTMLInputElement's FileList with the redacted File using DataTransfer
   * and strictly verify that the replacement actually took effect.
   */
  function replaceInputFileVerified(inputEl, redactedFile) {
    try {
      const dt = new DataTransfer();
      dt.items.add(redactedFile);
      inputEl.files = dt.files;

      if (!inputEl.files || inputEl.files.length === 0) {
        return { ok: false, reason: 'FileList remained empty after DataTransfer assignment.' };
      }
      const assigned = inputEl.files[0];
      if (assigned.name !== redactedFile.name || assigned.size !== redactedFile.size) {
        return {
          ok: false,
          reason: 'Browser rejected or altered FileList replacement; original file may still be present.',
        };
      }
      return { ok: true, file: assigned };
    } catch (err) {
      return { ok: false, reason: err?.message || 'DataTransfer replacement failed.' };
    }
  }

  window.__RAKSHA_ADAPTERS__ = {
    getActiveAdapter,
    replaceInputFileVerified,
    listSupportedSites: () => ADAPTERS.map((a) => ({ id: a.id, name: a.name, uploadMechanism: a.uploadMechanism })),
  };
})();
