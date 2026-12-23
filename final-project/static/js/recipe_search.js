/* ==========================================================================
   recipe_search.js -- AJAX search, favourites filter and pagination for the
   recipe list.

   The server renders the first page as HTML (so the page works without
   JavaScript); from then on every keystroke re-queries
   /api/recipes/search/ and re-renders the grid from JSON.
   ========================================================================== */

(function () {
  'use strict';

  const panel = document.getElementById('recipe-search-panel');
  if (!panel) return;

  const searchUrl = panel.dataset.searchUrl;
  const results = panel.querySelector('[data-results]');
  const status = panel.querySelector('#search-status');
  const input = panel.querySelector('[data-search-input]');
  const favouritesChip = panel.querySelector('[data-favourites-filter]');
  const prevButton = panel.querySelector('[data-page-prev]');
  const nextButton = panel.querySelector('[data-page-next]');
  const pageLabel = panel.querySelector('[data-page-label]');
  const pagination = panel.querySelector('[data-pagination]');

  const state = { query: input ? input.value : '', favourites: false, page: 1 };

  /**
   * Build the markup for one result.
   *
   * The structure mirrors templates/recipes/_recipe_card.html exactly; every
   * interpolated value goes through RB.escapeHtml first.
   */
  function cardHtml(recipe) {
    const esc = window.RB.escapeHtml;
    const url = '/recipes/' + encodeURIComponent(recipe.id) + '/';
    const thumb = recipe.image
      ? '<img src="' + esc(recipe.image) + '" alt="' + esc(recipe.title) + '">'
      : '<span class="placeholder" aria-hidden="true">🥘</span>';

    const tags = (recipe.tags || [])
      .map((tag) => '<span class="tag">' + esc(tag) + '</span>')
      .join('');

    return [
      '<article class="recipe-card" data-recipe-id="' + esc(recipe.id) + '">',
      '  <div class="thumb">' + thumb + '</div>',
      '  <div class="body">',
      '    <div class="meta-row">',
      '      <h3><a href="' + url + '">' + esc(recipe.title) + '</a></h3>',
      '      <button class="fav-btn" type="button" data-favourite="' + esc(recipe.id) + '"',
      '              aria-pressed="' + (recipe.is_favourite ? 'true' : 'false') + '"',
      '              title="' + (recipe.is_favourite ? 'Remove from favourites' : 'Add to favourites') + '">',
      '        <span aria-hidden="true">' + (recipe.is_favourite ? '\u2605' : '\u2606') + '</span>',
      '        <span class="visually-hidden">Toggle favourite</span>',
      '      </button>',
      '    </div>',
      recipe.description ? '    <p class="desc">' + esc(recipe.description) + '</p>' : '',
      '    <div class="meta">',
      '      <span class="pill">' + esc(recipe.prep_display) + '</span>',
      '      <span class="pill">Serves ' + esc(recipe.servings) + '</span>',
      '      <span class="pill">' + esc(recipe.ingredient_count) + ' ingredients</span>',
      '    </div>',
      tags ? '    <div class="meta">' + tags + '</div>' : '',
      '  </div>',
      '</article>',
    ].join('\n');
  }

  function emptyHtml() {
    const filtering = state.query || state.favourites;
    return [
      '<div class="empty-state" style="grid-column: 1 / -1;">',
      '  <span class="big" aria-hidden="true">' + (filtering ? '🔍' : '📖') + '</span>',
      filtering
        ? '  <p>No recipes match that search.</p>'
        : '  <p>No recipes yet. <a href="' + panel.dataset.createUrl + '">Add your first one</a>.</p>',
      '</div>',
    ].join('\n');
  }

  function describe(data) {
    const parts = [];
    parts.push(data.count + ' recipe' + (data.count === 1 ? '' : 's'));
    if (data.query) parts.push('matching “' + data.query + '”');
    if (data.favourites) parts.push('in favourites');
    return parts.join(' ') + '.';
  }

  function render(data) {
    if (!data.results.length) {
      results.innerHTML = emptyHtml();
    } else {
      results.innerHTML = data.results.map(cardHtml).join('\n');
    }

    window.RB.setText(status, describe(data));
    window.RB.setText(pageLabel, 'Page ' + data.page + ' of ' + data.num_pages);

    if (pagination) pagination.hidden = data.num_pages <= 1;
    if (prevButton) prevButton.disabled = !data.has_previous;
    if (nextButton) nextButton.disabled = !data.has_next;

    state.page = data.page;
  }

  async function load() {
    const params = new URLSearchParams();
    if (state.query) params.set('q', state.query);
    if (state.favourites) params.set('favourites', '1');
    params.set('page', String(state.page));

    results.setAttribute('aria-busy', 'true');
    const result = await window.RB.api(searchUrl + '?' + params.toString());
    results.setAttribute('aria-busy', 'false');

    if (!result.ok || !result.data.ok) {
      window.RB.setText(status, (result.data && result.data.error) || 'Search failed.');
      return;
    }
    render(result.data);
  }

  // --- Wiring ------------------------------------------------------------ //

  if (input) {
    // 250 ms is short enough to feel live and long enough to avoid firing a
    // request for every keystroke.
    const onType = window.RB.debounce(() => {
      state.query = input.value.trim();
      state.page = 1;
      load();
    }, 250);

    input.addEventListener('input', onType);
    input.addEventListener('search', () => {
      state.query = input.value.trim();
      state.page = 1;
      load();
    });
  }

  if (favouritesChip) {
    favouritesChip.addEventListener('click', () => {
      state.favourites = !state.favourites;
      state.page = 1;
      favouritesChip.setAttribute('aria-pressed', state.favourites ? 'true' : 'false');
      load();
    });
  }

  if (prevButton) {
    prevButton.addEventListener('click', () => {
      if (state.page > 1) { state.page -= 1; load(); }
    });
  }

  if (nextButton) {
    nextButton.addEventListener('click', () => {
      state.page += 1;
      load();
    });
  }

  // If the user un-favourites the last card while the favourites filter is on,
  // refresh so the grid does not show a stale card.
  document.addEventListener('favourite:changed', (event) => {
    if (state.favourites && !event.detail.isFavourite) load();
  });
})();
