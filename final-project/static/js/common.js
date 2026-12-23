/* ==========================================================================
   common.js -- helpers shared by every page.
   Loaded everywhere (see templates/recipes/base.html). Deliberately tiny and
   dependency-free so the app works with no build step and no CDN.
   ========================================================================== */

(function () {
  'use strict';

  /**
   * Read a cookie by name. Used to feed Django's CSRF token into fetch().
   * @param {string} name
   * @returns {string|null}
   */
  function readCookie(name) {
    const parts = document.cookie ? document.cookie.split(';') : [];
    for (const part of parts) {
      const [key, ...rest] = part.trim().split('=');
      if (key === name) return decodeURIComponent(rest.join('='));
    }
    return null;
  }

  /**
   * The CSRF token for unsafe requests. Reads the hidden input rendered by
   * {% csrf_token %} when available (works with CSRF_USE_SESSIONS) and falls
   * back to the csrftoken cookie.
   * @returns {string}
   */
  function csrfToken() {
    const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (input && input.value) return input.value;
    return readCookie('csrftoken') || '';
  }

  /**
   * fetch() wrapper for the JSON API: sends the CSRF header, attaches JSON,
   * and never throws on a 4xx -- callers inspect `ok` themselves.
   *
   * @param {string} url
   * @param {object} [options]
   * @param {string} [options.method] HTTP method, default GET.
   * @param {object} [options.body] Serialised as JSON.
   * @returns {Promise<{ok: boolean, status: number, data: object}>}
   */
  async function api(url, options) {
    const opts = options || {};
    const headers = { 'X-Requested-With': 'XMLHttpRequest' };
    const init = { method: opts.method || 'GET', headers, credentials: 'same-origin' };

    if (opts.body !== undefined) {
      headers['Content-Type'] = 'application/json';
      headers['X-CSRFToken'] = csrfToken();
      init.body = JSON.stringify(opts.body);
    } else if (init.method !== 'GET' && init.method !== 'HEAD') {
      // Mutating request with no payload still needs the CSRF header.
      headers['X-CSRFToken'] = csrfToken();
    }

    let response;
    try {
      response = await fetch(url, init);
    } catch (networkError) {
      return { ok: false, status: 0, data: { error: 'Network error. Is the server running?' } };
    }

    let data = {};
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
      try {
        data = await response.json();
      } catch (parseError) {
        data = { error: 'The server sent malformed JSON.' };
      }
    }
    return { ok: response.ok, status: response.status, data };
  }

  /** Debounce: wait for a pause in typing before firing a request. */
  function debounce(fn, wait) {
    let timer = null;
    return function debounced(...args) {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => fn.apply(this, args), wait);
    };
  }

  /** Replace an element's text content safely. */
  function setText(el, text) {
    if (el) el.textContent = text;
  }

  /** Toggle a button's busy state (disables it and marks it aria-busy). */
  function setBusy(el, busy) {
    if (!el) return;
    el.classList.toggle('is-busy', Boolean(busy));
    if ('disabled' in el) el.disabled = Boolean(busy);
    el.setAttribute('aria-busy', busy ? 'true' : 'false');
  }

  /**
   * Escapes text for safe HTML interpolation. Templates on the server side
   * auto-escape; anything the client renders must do it explicitly.
   */
  function escapeHtml(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => ({
      '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch]));
  }

  // --- Responsive nav ---------------------------------------------------- //
  function initNav() {
    const toggle = document.querySelector('[data-nav-toggle]');
    const nav = document.querySelector('[data-site-nav]');
    if (!toggle || !nav) return;

    toggle.addEventListener('click', () => {
      const open = nav.classList.toggle('is-open');
      toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    });

    // Close the menu after following a link, so the next page is not hidden
    // behind an open panel on a small screen.
    nav.addEventListener('click', (event) => {
      if (event.target.closest('a') && window.matchMedia('(max-width: 820px)').matches) {
        nav.classList.remove('is-open');
        toggle.setAttribute('aria-expanded', 'false');
      }
    });
  }

  document.addEventListener('DOMContentLoaded', initNav);

  // Public surface used by the page modules.
  window.RB = { api, csrfToken, debounce, setText, setBusy, escapeHtml };
})();
