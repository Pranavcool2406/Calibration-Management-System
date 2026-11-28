(function () {
  function ready(fn) {
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', fn);
    } else {
      fn();
    }
  }

  function initIcons() {
    if (window.lucide && typeof window.lucide.createIcons === 'function') {
      window.lucide.createIcons();
    }
  }

  function enhanceForms(root) {
    var scope = root || document;
    scope.querySelectorAll('form').forEach(function (form) {
      form.classList.add('gc-ds-form');
    });

    scope.querySelectorAll('input, select, textarea').forEach(function (control) {
      var tag = control.tagName.toLowerCase();
      var type = (control.getAttribute('type') || (tag === 'input' ? 'text' : '')).toLowerCase();
      if (type === 'hidden' || type === 'submit' || type === 'button' || type === 'reset') return;

      var field = control.closest('.gc-ds-field, .ds-field, .form-group, .field, .filter-field, .form-field, .track-form > div, .dc-form > div');
      if (field) field.classList.add('gc-ds-field');

      if (tag === 'textarea') {
        control.classList.add('gc-ds-textarea');
        return;
      }

      if (tag === 'select') {
        control.classList.add('gc-ds-select');
        return;
      }

      if (type === 'checkbox') {
        control.classList.add('gc-ds-check-input');
        var checkboxLabel = control.closest('label');
        if (checkboxLabel) checkboxLabel.classList.add('gc-ds-checkbox');
        return;
      }

      if (type === 'radio') {
        control.classList.add('gc-ds-radio-input');
        var radioLabel = control.closest('label');
        if (radioLabel) radioLabel.classList.add('gc-ds-radio');
        return;
      }

      if (type === 'date') {
        control.classList.add('gc-ds-date-picker');
        return;
      }

      if (type === 'file') {
        control.classList.add('gc-ds-file-input');
        return;
      }

      control.classList.add('gc-ds-input');
      if (type === 'search') control.classList.add('gc-ds-search-input');
    });
  }

  function enhanceTables(root) {
    var scope = root || document;
    scope.querySelectorAll('table').forEach(function (table) {
      table.classList.add('gc-ds-table');

      var wrapper = table.closest('.gc-ds-table-wrap, .ds-table-wrap, .table-card, .table-scroll, .table-wrapper, .table-responsive');
      if (!wrapper) {
        var parent = table.parentElement;
        if (parent && parent !== document.body) wrapper = parent;
      }
      if (wrapper) wrapper.classList.add('gc-ds-table-wrap');

      var actionColumnIndexes = [];
      table.querySelectorAll('thead th').forEach(function (header, index) {
        if ((header.textContent || '').trim().toLowerCase() === 'actions') {
          actionColumnIndexes.push(index + 1);
        }
      });

      table.querySelectorAll('.actions, .ds-actions, .report-actions, td.actions').forEach(function (actions) {
        actions.classList.add('gc-ds-table-actions');
      });

      actionColumnIndexes.forEach(function (columnIndex) {
        table.querySelectorAll('tbody tr').forEach(function (row) {
          var cell = row.children[columnIndex - 1];
          if (cell) cell.classList.add('gc-ds-table-actions');
        });
      });

      table.querySelectorAll('.gc-ds-table-actions a, .gc-ds-table-actions button, .actions a, .actions button, .ds-actions a, .ds-actions button, .report-actions a, .report-actions button, .icon, .ds-icon-btn').forEach(function (action) {
        action.classList.add('gc-ds-table-action');
      });

      table.querySelectorAll('.badge, .status, .status-badge, .status-pill, .superadmin-badge, .ds-badge').forEach(function (badge) {
        badge.classList.add('gc-ds-table-badge', 'gc-ds-table-status');
      });

      table.querySelectorAll('.empty, .empty-state, .ds-empty, td[colspan]').forEach(function (empty) {
        var text = (empty.textContent || '').trim().toLowerCase();
        if (empty.matches('.empty, .empty-state, .ds-empty') || text.indexOf('no ') === 0 || text.indexOf('nothing') === 0) {
          empty.classList.add('gc-ds-table-empty');
        }
      });
    });

    scope.querySelectorAll('.filter-card, .src-filter, .report-filters, .table-filters').forEach(function (filters) {
      filters.classList.add('gc-ds-table-filter');
    });

    scope.querySelectorAll('.pagination').forEach(function (pagination) {
      pagination.classList.add('gc-ds-pagination');
    });
  }

  function enhanceUiChrome(root) {
    var scope = root || document;

    scope.querySelectorAll('.ds-card, .form-card, .card, .panel, .content-card, .dashboard-card, .guide-card, .metric, .stat-card').forEach(function (card) {
      if (!card.closest('.barcode-label')) card.classList.add('gc-ds-card');
    });

    scope.querySelectorAll('.ds-page-head, .page-head, .header, .head, .track-head, .dc-head, .upload-head').forEach(function (header) {
      header.classList.add('gc-ds-page-section-head');
    });

    scope.querySelectorAll('.btn, .btn-primary, .btn-secondary, .btn-danger, .btn-success, .ds-button, .action-btn, .mini-action, .panel-link, .soft-link, button[type="submit"], input[type="submit"]').forEach(function (button) {
      if (button.closest('.gc-ds-table, .barcode-label') || button.classList.contains('src-tab') || button.classList.contains('flash-close') || button.classList.contains('topbar-icon-btn') || button.classList.contains('sidebar-toggle')) return;
      button.classList.add('gc-ds-button');
      if (button.classList.contains('primary') || button.classList.contains('btn-primary') || button.matches('button[type="submit"], input[type="submit"]')) {
        button.classList.add('gc-ds-button--primary');
      }
      if (button.classList.contains('danger') || button.classList.contains('btn-danger') || button.classList.contains('delete-btn')) {
        button.classList.add('gc-ds-button--danger');
      }
    });

    scope.querySelectorAll('.badge, .status-badge, .status-pill, .nabl-pill, .nabl-badge, .superadmin-badge, .ds-badge').forEach(function (badge) {
      if (badge.closest('.gc-ds-table')) return;
      badge.classList.add('gc-ds-badge');
    });

    scope.querySelectorAll('.dropdown, .dropdown-menu, .select-menu').forEach(function (dropdown) {
      dropdown.classList.add('gc-ds-ui-dropdown');
    });

    scope.querySelectorAll('.cms-modal, .gc-ds-modal').forEach(function (modal) {
      modal.classList.add('gc-ds-modal');
    });

    scope.querySelectorAll('.cms-toast, .flash').forEach(function (toastEl) {
      toastEl.classList.add('gc-ds-toast');
    });
  }

  function toast(message, type) {
    var stack = document.querySelector('.cms-toast-stack');
    if (!stack) {
      stack = document.createElement('div');
      stack.className = 'cms-toast-stack';
      document.body.appendChild(stack);
    }
    var item = document.createElement('div');
    item.className = 'cms-toast ' + (type || 'info');
    item.textContent = message;
    stack.appendChild(item);
    window.setTimeout(function () {
      item.style.opacity = '0';
      item.style.transform = 'translateY(-6px)';
      window.setTimeout(function () { item.remove(); }, 180);
    }, 3600);
  }

  function confirmDialog(message, title) {
    return new Promise(function (resolve) {
      var backdrop = document.createElement('div');
      backdrop.className = 'cms-modal-backdrop';
      backdrop.innerHTML = '' +
        '<div class="cms-modal" role="dialog" aria-modal="true">' +
        '<h3>' + (title || 'Please confirm') + '</h3>' +
        '<p></p>' +
        '<div class="cms-modal-actions">' +
        '<button type="button" class="cms-modal-cancel">Cancel</button>' +
        '<button type="button" class="cms-modal-confirm">Continue</button>' +
        '</div>' +
        '</div>';
      backdrop.querySelector('p').textContent = message || 'Are you sure you want to continue?';
      document.body.appendChild(backdrop);
      var cancel = backdrop.querySelector('.cms-modal-cancel');
      var confirm = backdrop.querySelector('.cms-modal-confirm');
      function close(result) {
        backdrop.remove();
        resolve(result);
      }
      cancel.focus();
      cancel.addEventListener('click', function () { close(false); });
      confirm.addEventListener('click', function () { close(true); });
      backdrop.addEventListener('click', function (event) {
        if (event.target === backdrop) close(false);
      });
      document.addEventListener('keydown', function esc(event) {
        if (event.key === 'Escape') {
          document.removeEventListener('keydown', esc);
          close(false);
        }
      });
    });
  }

  ready(function () {
    enhanceForms(document);
    enhanceTables(document);
    enhanceUiChrome(document);
    initIcons();

    var collapsed = localStorage.getItem('cms.sidebar.collapsed') === '1';
    if (collapsed) document.body.classList.add('sidebar-collapsed');

    document.querySelectorAll('[data-sidebar-toggle]').forEach(function (button) {
      button.addEventListener('click', function () {
        if (window.matchMedia('(max-width: 768px)').matches) {
          document.body.classList.toggle('mobile-sidebar-open');
          return;
        }
        document.body.classList.toggle('sidebar-collapsed');
        localStorage.setItem('cms.sidebar.collapsed', document.body.classList.contains('sidebar-collapsed') ? '1' : '0');
      });
    });

    document.querySelectorAll('.flash').forEach(function (flash) {
      window.setTimeout(function () {
        if (flash && flash.parentNode) flash.remove();
      }, 5500);
    });

    document.querySelectorAll('form').forEach(function (form) {
      form.addEventListener('submit', function () {
        var submitter = form.querySelector('button[type="submit"], input[type="submit"]');
        if (submitter && !submitter.disabled) {
          submitter.dataset.originalText = submitter.textContent;
          submitter.classList.add('is-loading');
        }
      });
    });

    document.querySelectorAll('[data-confirm], form[action*="delete"] button[type="submit"]').forEach(function (el) {
      el.addEventListener('click', function (event) {
        var message = el.getAttribute('data-confirm') || 'Are you sure you want to continue?';
        var form = el.closest('form');
        var href = el.getAttribute('href');
        event.preventDefault();
        confirmDialog(message).then(function (ok) {
          if (!ok) return;
          if (form) {
            if (el.name) {
              var hidden = document.createElement('input');
              hidden.type = 'hidden';
              hidden.name = el.name;
              hidden.value = el.value || '';
              form.appendChild(hidden);
            }
            form.submit();
          } else if (href) {
            window.location = href;
          }
        });
      });
    });

    document.querySelectorAll('form[data-confirm]').forEach(function (form) {
      form.addEventListener('submit', function (event) {
        if (form.dataset.confirmed === '1') return;
        event.preventDefault();
        confirmDialog(form.dataset.confirm).then(function (ok) {
          if (!ok) return;
          form.dataset.confirmed = '1';
          form.submit();
        });
      });
    });

    document.body.addEventListener('htmx:beforeRequest', function () {
      document.body.classList.add('cms-loading');
    });
    document.body.addEventListener('htmx:afterRequest', function () {
      document.body.classList.remove('cms-loading');
      enhanceForms(document);
      enhanceTables(document);
      enhanceUiChrome(document);
      initIcons();
    });

    var uiObserver = new MutationObserver(function (mutations) {
      var shouldEnhance = mutations.some(function (mutation) {
        return Array.prototype.some.call(mutation.addedNodes, function (node) {
          if (node.nodeType !== 1 || !node.matches) return false;
          return (
            node.matches('input, select, textarea, form, table, .filter-card, .src-filter, .report-filters, .table-filters, .pagination, .btn, .btn-primary, .btn-secondary, .ds-button, .ds-card, .form-card, .badge, .status-badge, .cms-modal, .cms-toast, .flash') ||
            node.querySelector('input, select, textarea, form, table, .filter-card, .src-filter, .report-filters, .table-filters, .pagination, .btn, .btn-primary, .btn-secondary, .ds-button, .ds-card, .form-card, .badge, .status-badge, .cms-modal, .cms-toast, .flash')
          );
        });
      });
      if (shouldEnhance) {
        enhanceForms(document);
        enhanceTables(document);
        enhanceUiChrome(document);
      }
    });
    uiObserver.observe(document.body, { childList: true, subtree: true });

    window.cmsToast = toast;
    window.cmsAlert = function (message, type) { toast(message, type || 'info'); };
    window.cmsConfirm = confirmDialog;
  });
})();
