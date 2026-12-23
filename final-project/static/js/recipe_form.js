/* ==========================================================================
   recipe_form.js -- dynamic ingredient and step rows.

   The Django formset renders an `empty_form` as a hidden prototype row with
   the literal placeholder `__prefix__`. Adding a row clones that prototype,
   swaps the placeholder for the next index and bumps TOTAL_FORMS, which is
   exactly what a server-rendered formset expects on submit.

   Removing a row:
     * a row that already exists in the database (it has a hidden `id`) is
       marked by ticking its DELETE checkbox, so the server deletes it;
     * a brand-new row is simply detached, and TOTAL_FORMS is left alone --
       the formset tolerates trailing gaps in its index sequence.
   ========================================================================== */

(function () {
  'use strict';

  const form = document.getElementById('recipe-form');
  if (!form) return;

  /** Configuration per formset: container, template, management inputs. */
  const FORMSETS = {
    ingredients: {
      rowsId: 'ingredient-rows',
      templateId: 'ingredient-template',
      prefix: 'ingredients',
      hintId: 'ingredient-empty-hint',
      numbered: false,
    },
    steps: {
      rowsId: 'step-rows',
      templateId: 'step-template',
      prefix: 'steps',
      hintId: 'step-empty-hint',
      numbered: true,
    },
  };

  /**
   * Give every visible step row a fresh 1..n number, so removing the second of
   * four steps does not leave a hole in the numbering.
   */
  function renumberSteps(rowsId) {
    const container = document.getElementById(rowsId);
    if (!container) return;
    let number = 0;
    container.querySelectorAll('[data-row]').forEach((row) => {
      if (row.classList.contains('is-marked-deleted')) return;
      number += 1;
      const badge = row.querySelector('[data-step-number]');
      if (badge) badge.textContent = String(number);
    });
  }

  /** Show/hide the "nothing here yet" hint for a formset. */
  function refreshHint(config) {
    const container = document.getElementById(config.rowsId);
    const hint = document.getElementById(config.hintId);
    if (!container || !hint) return;
    const visible = container.querySelectorAll('[data-row]').length;
    hint.hidden = visible > 0;
  }

  /**
   * Append a blank row cloned from the hidden prototype.
   * @param {string} key "ingredients" or "steps"
   */
  function addRow(key) {
    const config = FORMSETS[key];
    if (!config) return;

    const container = document.getElementById(config.rowsId);
    const template = document.getElementById(config.templateId);
    if (!container || !template) return;

    const totalInput = form.querySelector(
      'input[name="' + config.prefix + '-TOTAL_FORMS"]'
    );
    if (!totalInput) return;

    const index = parseInt(totalInput.value, 10) || 0;
    const prototype = template.querySelector('[data-row]');
    if (!prototype) return;

    // Swap the __prefix__ placeholder for a real form index.
    const html = prototype.outerHTML.split('__prefix__').join(String(index));
    const wrapper = document.createElement('div');
    wrapper.innerHTML = html;
    const newRow = wrapper.firstElementChild;

    // Clear any value Django may have rendered into the prototype.
    newRow.querySelectorAll('input, textarea, select').forEach((field) => {
      if (field.type === 'checkbox' || field.type === 'radio') {
        field.checked = false;
      } else if (field.type !== 'hidden') {
        field.value = '';
      }
    });

    container.appendChild(newRow);
    totalInput.value = String(index + 1);

    if (config.numbered) renumberSteps(config.rowsId);
    refreshHint(config);

    const firstField = newRow.querySelector('input:not([type="hidden"]), textarea');
    if (firstField) firstField.focus();
  }

  /**
   * Remove a row. Existing rows are soft-deleted through the formset's DELETE
   * checkbox; unsaved rows are detached from the DOM.
   */
  function removeRow(button) {
    const row = button.closest('[data-row]');
    if (!row) return;

    const container = row.parentElement;
    const key = Object.keys(FORMSETS).find(
      (candidate) => FORMSETS[candidate].rowsId === container.id
    );
    const config = FORMSETS[key];

    const deleteBox = row.querySelector('input[type="checkbox"][name$="-DELETE"]');
    const idField = row.querySelector('input[name$="-id"]');
    const isSaved = Boolean(idField && idField.value);

    if (isSaved && deleteBox) {
      // Keep the row in the DOM (the checkbox must be submitted) but make it
      // obvious it is going away, and disable the inputs so they are ignored.
      deleteBox.checked = true;
      row.classList.add('is-marked-deleted');
      row.querySelectorAll('input:not([type="checkbox"]), textarea, select').forEach((field) => {
        field.disabled = true;
      });
      window.RB.setText(button, 'Undo');
      button.classList.remove('btn-danger');
    } else {
      row.remove();
      const totalInput = form.querySelector(
        'input[name="' + config.prefix + '-TOTAL_FORMS"]'
      );
      // Do not decrement: a gap in the index sequence is fine for a formset.
      if (totalInput) totalInput.dataset.removed = 'true';
    }

    if (config.numbered) renumberSteps(config.rowsId);
    refreshHint(config);
  }

  /** Bring a soft-deleted row back. */
  function undoRow(button) {
    const row = button.closest('[data-row]');
    if (!row) return;
    const deleteBox = row.querySelector('input[type="checkbox"][name$="-DELETE"]');
    if (deleteBox) deleteBox.checked = false;
    row.classList.remove('is-marked-deleted');
    row.querySelectorAll('input, textarea, select').forEach((field) => {
      if (field.type !== 'checkbox') field.disabled = false;
    });
    window.RB.setText(button, '✕');
    button.classList.add('btn-danger');
  }

  // --- Events ------------------------------------------------------------ //

  form.addEventListener('click', (event) => {
    const addButton = event.target.closest('[data-add-row]');
    if (addButton) {
      addRow(addButton.getAttribute('data-add-row'));
      return;
    }

    const removeButton = event.target.closest('[data-remove-row]');
    if (removeButton) {
      const row = removeButton.closest('[data-row]');
      if (row && row.classList.contains('is-marked-deleted')) {
        undoRow(removeButton);
      } else {
        removeRow(removeButton);
      }
    }
  });

  // Client-side courtesy checks. The server validates again -- this only saves
  // a round trip for the obvious mistakes.
  form.addEventListener('submit', (event) => {
    let complaint = null;

    const titleField = form.querySelector('#id_title');
    if (titleField && !titleField.value.trim()) {
      complaint = 'Please give the recipe a title.';
      titleField.focus();
    }

    if (!complaint) {
      const quantities = form.querySelectorAll('input[name$="-quantity"]');
      for (const field of quantities) {
        if (field.disabled || !field.value) continue;
        const value = Number(field.value);
        if (!Number.isFinite(value) || value <= 0) {
          complaint = 'Every ingredient quantity must be greater than zero.';
          field.focus();
          break;
        }
      }
    }

    if (complaint) {
      event.preventDefault();
      window.alert(complaint);
    }
  });

  // --- Initial state ----------------------------------------------------- //
  Object.keys(FORMSETS).forEach((key) => {
    refreshHint(FORMSETS[key]);
    if (FORMSETS[key].numbered) renumberSteps(FORMSETS[key].rowsId);
  });
})();
