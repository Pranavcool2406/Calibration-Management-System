/* Global Calibration CMS Design System interactions.
   Standalone file. Not applied to pages until explicitly included. */
(function () {
  function initDropdowns(root) {
    (root || document).querySelectorAll('[data-gc-ds-dropdown]').forEach(function (button) {
      if (button.dataset.gcDsReady === '1') return;
      button.dataset.gcDsReady = '1';
      button.addEventListener('click', function () {
        var menu = button.parentElement.querySelector('.gc-ds-dropdown__menu');
        if (!menu) return;
        menu.hidden = !menu.hidden;
      });
    });
  }

  function closeDropdowns(event) {
    document.querySelectorAll('.gc-ds-dropdown').forEach(function (dropdown) {
      if (dropdown.contains(event.target)) return;
      var menu = dropdown.querySelector('.gc-ds-dropdown__menu');
      if (menu) menu.hidden = true;
    });
  }

  function openModal(id) {
    var modal = document.getElementById(id);
    if (modal) modal.hidden = false;
  }

  function closeModal(id) {
    var modal = document.getElementById(id);
    if (modal) modal.hidden = true;
  }

  function toast(message, variant) {
    var stack = document.querySelector('.gc-ds-toast-stack');
    if (!stack) {
      stack = document.createElement('div');
      stack.className = 'gc-ds-toast-stack';
      document.body.appendChild(stack);
    }
    var item = document.createElement('div');
    item.className = 'gc-ds-toast gc-ds-toast--' + (variant || 'info');
    item.textContent = message;
    stack.appendChild(item);
    window.setTimeout(function () {
      item.remove();
    }, 3600);
  }

  document.addEventListener('DOMContentLoaded', function () {
    initDropdowns(document);
    document.addEventListener('click', closeDropdowns);
  });

  window.gcDesignSystem = {
    initDropdowns: initDropdowns,
    openModal: openModal,
    closeModal: closeModal,
    toast: toast
  };
})();
