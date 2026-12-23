/* ==========================================================================
   favourites.js -- toggle a recipe's favourite flag via fetch().

   Works on the recipe list and the recipe detail page because it uses event
   delegation on the document: any element with `data-favourite="<id>"` is a
   toggle button. The server is the source of truth; the button is only
   updated from the response, so a failed request leaves the UI unchanged.
   ========================================================================== */

(function () {
  'use strict';

  const STAR_ON = '\u2605';   // ★
  const STAR_OFF = '\u2606';  // ☆

  /**
   * Reflect the server's answer on the clicked button.
   * @param {HTMLElement} button
   * @param {boolean} isFavourite
   */
  function paint(button, isFavourite) {
    button.setAttribute('aria-pressed', isFavourite ? 'true' : 'false');
    button.title = isFavourite ? 'Remove from favourites' : 'Add to favourites';
    button.classList.toggle('is-favourite', isFavourite);

    const glyph = button.querySelector('span[aria-hidden="true"]');
    if (glyph) glyph.textContent = isFavourite ? STAR_ON : STAR_OFF;

    // The detail page spells the state out in a label next to the star.
    const label = button.querySelector('[data-favourite-label]');
    if (label) label.textContent = isFavourite ? 'Favourited' : 'Favourite';
  }

  document.addEventListener('click', async (event) => {
    const button = event.target.closest('[data-favourite]');
    if (!button) return;
    event.preventDefault();

    const recipeId = button.getAttribute('data-favourite');
    if (!recipeId) return;

    window.RB.setBusy(button, true);
    const result = await window.RB.api('/api/recipes/' + encodeURIComponent(recipeId) + '/favourite/', {
      method: 'POST',
      body: {},
    });
    window.RB.setBusy(button, false);

    if (!result.ok || !result.data.ok) {
      const message = (result.data && result.data.error) || 'Could not update the favourite.';
      button.title = message;
      return;
    }

    paint(button, result.data.is_favourite);

    // Other parts of the page (e.g. a favourites-only filter) may care.
    document.dispatchEvent(new CustomEvent('favourite:changed', {
      detail: {
        id: result.data.id,
        isFavourite: result.data.is_favourite,
        favouriteCount: result.data.favourite_count,
      },
    }));
  });
})();
