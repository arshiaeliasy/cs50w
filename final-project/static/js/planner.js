/* ==========================================================================
   planner.js -- HTML5 drag-and-drop for the weekly meal planner.

   Every slot is a drop target (`data-drop-slot`, carrying its own date and
   meal). Every filled slot contains a chip (`draggable="true"`) that knows its
   plan-entry id. A drop sends one request to /api/plan/<id>/move/; the DOM is
   only rearranged after the server confirms, so the grid can never drift out
   of sync with the database.

   Dropping onto an occupied slot swaps the two meals -- the server performs
   the swap in a transaction, and the client mirrors it.

   Touch and keyboard users are not left out: the same "move" API is reachable
   through each empty slot's "+ Add" button (a <dialog> picker) and through the
   recipe detail page's "Add to planner" form.
   ========================================================================== */

(function () {
  'use strict';

  const grid = document.getElementById('planner-grid');
  if (!grid) return;

  const planUrl = grid.dataset.planUrl;
  const moveBase = grid.dataset.moveBase;
  const status = document.getElementById('planner-status');
  const dialog = document.getElementById('add-meal-dialog');
  const dialogForm = document.getElementById('add-meal-form');
  const dialogSlotLabel = dialog ? dialog.querySelector('[data-dialog-slot]') : null;

  const recipeIndex = {};
  try {
    JSON.parse(grid.dataset.recipes || '[]').forEach((recipe) => {
      recipeIndex[String(recipe.id)] = recipe;
    });
  } catch (parseError) {
    // A malformed data attribute should not break the whole page.
    console.warn('Could not read the recipe index:', parseError);
  }

  let draggedChip = null;
  let pendingSlot = null; // { date, meal } chosen in the dialog

  function say(message) {
    window.RB.setText(status, message);
  }

  function slotFor(date, meal) {
    return grid.querySelector(
      '[data-drop-slot][data-date="' + date + '"][data-meal="' + meal + '"]'
    );
  }

  function emptyButtonHtml(date, meal, label) {
    return [
      '<button class="slot-empty" type="button" data-add-meal',
      '        data-date="' + window.RB.escapeHtml(date) + '"',
      '        data-meal="' + window.RB.escapeHtml(meal) + '"',
      '        data-label="' + window.RB.escapeHtml(label) + '">',
      '  + Add',
      '</button>',
    ].join('\n');
  }

  /** Markup for a filled slot, matching recipes/templates/recipes/planner.html. */
  function chipHtml(entry) {
    const esc = window.RB.escapeHtml;
    const title = esc(entry.recipe_title);
    return [
      '<div class="meal-chip" draggable="true"',
      '     data-entry-id="' + esc(entry.id) + '"',
      '     data-date="' + esc(entry.date) + '"',
      '     data-meal="' + esc(entry.meal) + '"',
      '     data-title="' + title + '"',
      '     title="' + title + ' (serves ' + esc(entry.servings) + ') — drag to move">',
      '  <span>',
      '    <span class="title">' + title + '</span><br>',
      '    <span class="small">serves ' + esc(entry.servings) + '</span>',
      '  </span>',
      '  <button class="btn btn-sm btn-ghost remove-meal" type="button"',
      '          data-remove-meal="' + esc(entry.id) + '"',
      '          aria-label="Remove ' + title + ' from this slot">✕</button>',
      '</div>',
    ].join('\n');
  }

  function setSlotContent(slot, html) {
    const label = slot.querySelector('.slot-label');
    slot.innerHTML = '';
    if (label) slot.appendChild(label);
    slot.insertAdjacentHTML('beforeend', html);
  }

  function placeEmpty(slot) {
    setSlotContent(
      slot,
      emptyButtonHtml(
        slot.dataset.date,
        slot.dataset.meal,
        (slot.querySelector('.slot-label') || {}).textContent || ''
      )
    );
  }

  function paintChip(chip, entry) {
    chip.dataset.entryId = entry.id;
    chip.dataset.date = entry.date;
    chip.dataset.meal = entry.meal;
    setSlotContent(slotFor(entry.date, entry.meal), chipHtml(entry));
  }

  function serialiseChip(chip) {
    return {
      id: chip.dataset.entryId,
      date: chip.dataset.date,
      meal: chip.dataset.meal,
      recipe_title: chip.dataset.title,
      servings: '1',
    };
  }

  // --- Drag and drop ----------------------------------------------------- //

  grid.addEventListener('dragstart', (event) => {
    const chip = event.target.closest('.meal-chip');
    if (!chip) return;
    draggedChip = chip;
    chip.classList.add('is-dragging');
    // Firefox refuses to start a drag unless some data is set.
    event.dataTransfer.setData('text/plain', chip.dataset.entryId || '');
    event.dataTransfer.effectAllowed = 'move';
  });

  grid.addEventListener('dragend', () => {
    if (draggedChip) draggedChip.classList.remove('is-dragging');
    grid.querySelectorAll('.is-drop-target').forEach((slot) => {
      slot.classList.remove('is-drop-target');
    });
    draggedChip = null;
  });

  grid.addEventListener('dragover', (event) => {
    const slot = event.target.closest('[data-drop-slot]');
    if (!slot || !draggedChip) return;
    event.preventDefault(); // required to allow the drop
    event.dataTransfer.dropEffect = 'move';
    grid.querySelectorAll('.is-drop-target').forEach((other) => {
      if (other !== slot) other.classList.remove('is-drop-target');
    });
    slot.classList.add('is-drop-target');
  });

  grid.addEventListener('dragleave', (event) => {
    const slot = event.target.closest('[data-drop-slot]');
    if (slot && !slot.contains(event.relatedTarget)) {
      slot.classList.remove('is-drop-target');
    }
  });

  grid.addEventListener('drop', async (event) => {
    const slot = event.target.closest('[data-drop-slot]');
    if (!slot || !draggedChip) return;
    event.preventDefault();
    slot.classList.remove('is-drop-target');

    const chip = draggedChip;
    const targetDate = slot.dataset.date;
    const targetMeal = slot.dataset.meal;

    if (chip.dataset.date === targetDate && chip.dataset.meal === targetMeal) {
      return; // dropped back where it started
    }

    const entryId = chip.dataset.entryId;
    const originDate = chip.dataset.date;
    const originMeal = chip.dataset.meal;
    const originSlot = slotFor(originDate, originMeal);
    const occupantChip = slot.querySelector('.meal-chip');
    const occupant = occupantChip ? serialiseChip(occupantChip) : null;

    window.RB.setBusy(chip, true);
    const result = await window.RB.api(moveBase + encodeURIComponent(entryId) + '/move/', {
      method: 'POST',
      body: { date: targetDate, meal: targetMeal },
    });
    window.RB.setBusy(chip, false);

    if (!result.ok || !result.data.ok) {
      say((result.data && result.data.error) || 'Could not move that meal.');
      return;
    }

    const moved = result.data.entry;

    // Rebuild both affected slots from the server's answer.
    if (occupant) {
      // A swap: the occupant takes over the slot the dragged chip left.
      setSlotContent(
        slotFor(originDate, originMeal),
        chipHtml({
          id: occupant.id,
          date: originDate,
          meal: originMeal,
          recipe_title: occupant.recipe_title,
          servings: occupant.servings,
        })
      );
    } else {
      placeEmpty(originSlot);
    }
    setSlotContent(slotFor(moved.date, moved.meal), chipHtml(moved));

    say(
      occupant
        ? 'Swapped “' + moved.recipe_title + '” with “' + occupant.recipe_title + '”.'
        : 'Moved “' + moved.recipe_title + '” to ' + moved.meal + '.'
    );
  });

  // --- Remove and add ---------------------------------------------------- //

  grid.addEventListener('click', async (event) => {
    const removeButton = event.target.closest('[data-remove-meal]');
    if (removeButton) {
      const chip = removeButton.closest('.meal-chip');
      const slot = removeButton.closest('[data-drop-slot]');
      const entryId = removeButton.getAttribute('data-remove-meal');
      const title = chip ? chip.dataset.title : 'that meal';

      window.RB.setBusy(removeButton, true);
      const result = await window.RB.api(moveBase + encodeURIComponent(entryId) + '/', {
        method: 'DELETE',
      });
      if (!result.ok || !result.data.ok) {
        window.RB.setBusy(removeButton, false);
        say((result.data && result.data.error) || 'Could not remove that meal.');
        return;
      }
      placeEmpty(slot);
      say('Removed “' + title + '”.');
      return;
    }

    const addButton = event.target.closest('[data-add-meal]');
    if (addButton) {
      pendingSlot = {
        date: addButton.dataset.date,
        meal: addButton.dataset.meal,
        label: addButton.dataset.label || addButton.dataset.meal,
      };
      if (dialog && typeof dialog.showModal === 'function') {
        window.RB.setText(dialogSlotLabel, pendingSlot.label);
        dialog.showModal();
      } else {
        // <dialog> unsupported: fall back to a prompt-free default of the
        // first recipe, so the slot is still usable.
        const firstId = Object.keys(recipeIndex)[0];
        if (firstId) assignRecipe(firstId, pendingSlot);
        else say('Add a recipe first, then plan it here.');
      }
    }
  });

  /** POST a new plan entry for the slot the dialog was opened on. */
  async function assignRecipe(recipeId, slotInfo, servings) {
    const result = await window.RB.api(planUrl, {
      method: 'POST',
      body: {
        recipe_id: Number(recipeId),
        date: slotInfo.date,
        meal: slotInfo.meal,
        servings: Number(servings) || 1,
      },
    });

    if (!result.ok || !result.data.ok) {
      say((result.data && result.data.error) || 'Could not add that meal.');
      return false;
    }

    const entry = result.data.entry;
    setSlotContent(slotFor(entry.date, entry.meal), chipHtml(entry));
    say(
      result.data.replaced
        ? 'Replaced “' + result.data.replaced + '” with “' + entry.recipe_title + '”.'
        : 'Added “' + entry.recipe_title + '” to ' + slotInfo.label + '.'
    );
    if (dialog && dialog.open) dialog.close();
    return true;
  }

  if (dialogForm) {
    dialogForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      if (!pendingSlot) return;
      const recipeId = dialogForm.querySelector('#dialog-recipe').value;
      const servings = dialogForm.querySelector('#dialog-servings').value;
      await assignRecipe(recipeId, pendingSlot, servings);
    });
  }

  if (dialog) {
    const cancel = dialog.querySelector('[data-dialog-cancel]');
    if (cancel) cancel.addEventListener('click', () => dialog.close());
  }
})();
