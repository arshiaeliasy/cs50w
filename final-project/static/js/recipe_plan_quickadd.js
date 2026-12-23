/* ==========================================================================
   recipe_plan_quickadd.js -- the "Add to planner" form on a recipe's page.

   Same API as the planner's drag-and-drop, exposed as a plain form so a recipe
   can be scheduled without visiting the planner first (and so the feature is
   reachable on a phone without dragging).
   ========================================================================== */

(function () {
  'use strict';

  const form = document.querySelector('[data-plan-form]');
  if (!form) return;

  const url = form.dataset.planUrl;
  const feedback = form.querySelector('[data-plan-feedback]');
  const dateField = form.querySelector('input[name="date"]');
  const submitButton = form.querySelector('button[type="submit"]');

  // Default to today so the common case is one click.
  if (dateField && !dateField.value) {
    const today = new Date();
    const iso = [
      today.getFullYear(),
      String(today.getMonth() + 1).padStart(2, '0'),
      String(today.getDate()).padStart(2, '0'),
    ].join('-');
    dateField.value = iso;
  }

  form.addEventListener('submit', async (event) => {
    event.preventDefault();

    const payload = {
      recipe_id: Number(form.querySelector('input[name="recipe_id"]').value),
      date: dateField.value,
      meal: form.querySelector('select[name="meal"]').value,
      servings: Number(form.querySelector('input[name="servings"]').value) || 1,
    };

    window.RB.setBusy(submitButton, true);
    const result = await window.RB.api(url, { method: 'POST', body: payload });
    window.RB.setBusy(submitButton, false);

    if (!result.ok || !result.data.ok) {
      let message = (result.data && result.data.error) || 'Could not add that to the plan.';
      if (result.data && result.data.errors && result.data.errors.servings) {
        message = result.data.errors.servings.map((error) => error.message).join(' ');
      }
      window.RB.setText(feedback, message);
      return;
    }

    window.RB.setText(
      feedback,
      result.data.replaced
        ? 'Replaced “' + result.data.replaced + '” in that slot.'
        : 'Added to the plan.'
    );
  });
})();
