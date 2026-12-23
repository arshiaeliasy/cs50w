/* ==========================================================================
   shopping_list.js -- tick items off, and add manual items.

   Ticking posts to /api/shopping/<id>/toggle/ and the checkbox state comes
   back from the server, so a failed request rolls the UI back rather than
   pretending the item was saved. The progress bar and counter are updated
   from the API's own checked/total counts.
   ========================================================================== */

(function () {
  'use strict';

  const panel = document.getElementById('shopping-panel');
  if (!panel) return;

  const list = document.getElementById('shopping-items');
  const toggleBase = panel.dataset.toggleBase;
  const progressBar = document.getElementById('shopping-progress-bar');
  const progressLabel = document.getElementById('shopping-progress-label');
  const addForm = document.getElementById('add-item-form');
  const feedback = addForm ? addForm.querySelector('[data-add-feedback]') : null;

  function paintProgress(checked, total) {
    window.RB.setText(progressLabel, checked + ' of ' + total + ' done');
    if (progressBar) {
      progressBar.style.width = (total ? Math.round((checked / total) * 100) : 0) + '%';
    }
  }

  function renderItem(item) {
    const esc = window.RB.escapeHtml;
    return [
      '<li class="shopping-item' + (item.is_checked ? ' is-checked' : '') + '"',
      '    data-item-id="' + esc(item.id) + '">',
      '  <input type="checkbox" data-toggle-item="' + esc(item.id) + '"',
      '         id="item-' + esc(item.id) + '"' + (item.is_checked ? ' checked' : '') + '>',
      '  <label class="item-name" for="item-' + esc(item.id) + '">' + esc(item.name) + '</label>',
      item.is_manual ? '  <span class="manual-flag">added by you</span>' : '',
      '  <span class="item-qty">' + esc(item.quantity_display) +
        (item.unit ? ' ' + esc(item.unit) : '') + '</span>',
      '</li>',
    ].join('\n');
  }

  list.addEventListener('change', async (event) => {
    const checkbox = event.target.closest('[data-toggle-item]');
    if (!checkbox) return;

    const row = checkbox.closest('.shopping-item');
    const desired = checkbox.checked;

    window.RB.setBusy(row, true);
    const result = await window.RB.api(
      toggleBase + encodeURIComponent(checkbox.getAttribute('data-toggle-item')) + '/toggle/',
      { method: 'POST', body: { is_checked: desired } }
    );
    window.RB.setBusy(row, false);

    if (!result.ok || !result.data.ok) {
      checkbox.checked = !desired; // put the UI back how it was
      window.RB.setText(feedback, (result.data && result.data.error) || 'Could not save that tick.');
      return;
    }

    checkbox.checked = result.data.is_checked;
    row.classList.toggle('is-checked', result.data.is_checked);
    paintProgress(result.data.checked_count, result.data.total_count);
  });

  if (addForm) {
    addForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      const nameField = addForm.querySelector('#new-item-name');
      const name = nameField.value.trim();
      if (!name) {
        window.RB.setText(feedback, 'Give the item a name first.');
        nameField.focus();
        return;
      }

      const payload = {
        name: name,
        quantity: addForm.querySelector('#new-item-qty').value || '1',
        unit: addForm.querySelector('#new-item-unit').value.trim(),
        week: panel.dataset.week,
      };

      window.RB.setBusy(addForm.querySelector('button[type="submit"]'), true);
      const result = await window.RB.api(addForm.dataset.addUrl, { method: 'POST', body: payload });
      window.RB.setBusy(addForm.querySelector('button[type="submit"]'), false);

      if (!result.ok || !result.data.ok) {
        window.RB.setText(feedback, (result.data && result.data.error) || 'Could not add that item.');
        return;
      }

      const item = result.data.item;
      const existing = list.querySelector('.shopping-item[data-item-id="' + item.id + '"]');
      if (existing) {
        existing.outerHTML = renderItem(item);
      } else {
        // Drop the "nothing to buy" placeholder if this is the first item.
        const placeholder = list.querySelector('.empty-state');
        if (placeholder) placeholder.remove();
        list.insertAdjacentHTML('beforeend', renderItem(item));
      }

      window.RB.setText(feedback, result.data.created ? 'Added.' : 'Added to the existing line.');
      nameField.value = '';
      addForm.querySelector('#new-item-qty').value = '1';
      addForm.querySelector('#new-item-unit').value = '';
      nameField.focus();
    });
  }
})();
