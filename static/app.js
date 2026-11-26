// CartheX — small progressive enhancements. Loaded as an external, deferred file (CSP: script-src 'self').
// Everything works without JavaScript; this only adds comfort.
(function () {
  'use strict';

  // Show / hide password
  document.querySelectorAll('input[type="password"]').forEach(function (input) {
    var wrap = document.createElement('div');
    wrap.className = 'password-wrap';
    input.parentNode.insertBefore(wrap, input);
    wrap.appendChild(input);
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'password-toggle';
    btn.textContent = 'Afficher';
    btn.setAttribute('aria-controls', input.id);
    btn.setAttribute('aria-pressed', 'false');
    btn.addEventListener('click', function () {
      var show = input.type === 'password';
      input.type = show ? 'text' : 'password';
      btn.textContent = show ? 'Masquer' : 'Afficher';
      btn.setAttribute('aria-pressed', String(show));
      input.focus();
    });
    wrap.appendChild(btn);
  });

  // File pickers: show the chosen file name, highlight on drag
  document.querySelectorAll('.drop').forEach(function (drop) {
    var input = drop.querySelector('input[type="file"]');
    var name = drop.querySelector('.drop__name');
    var title = drop.querySelector('.drop__title');
    if (!input || !name) return;
    var original = name.textContent;
    input.addEventListener('change', function () {
      var file = input.files && input.files[0];
      drop.classList.toggle('has-file', !!file);
      if (file && input.files.length > 1) {
        name.textContent = input.files.length + ' photos choisies';
        if (title) title.textContent = 'Photos choisies';
      } else if (file) {
        var size = file.size < 1048576
          ? Math.max(1, Math.round(file.size / 1024)) + ' Ko'
          : (file.size / 1048576).toFixed(1).replace('.', ',') + ' Mo';
        name.textContent = file.name + ' (' + size + ')';
        if (title) title.textContent = 'Fichier choisi';
      } else {
        name.textContent = original;
      }
    });
    ['dragenter', 'dragover'].forEach(function (ev) {
      drop.addEventListener(ev, function () { drop.classList.add('is-dragover'); });
    });
    ['dragleave', 'drop'].forEach(function (ev) {
      drop.addEventListener(ev, function () { drop.classList.remove('is-dragover'); });
    });
  });

  // Dismiss messages
  document.querySelectorAll('.flash').forEach(function (flash) {
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'flash__close';
    btn.setAttribute('aria-label', 'Fermer ce message');
    btn.textContent = '×';
    btn.addEventListener('click', function () {
      flash.classList.add('is-leaving');
      flash.addEventListener('animationend', function () { flash.remove(); }, { once: true });
    });
    flash.appendChild(btn);
  });

  // One click = one submission (no double SMS, no double upload)
  document.querySelectorAll('form').forEach(function (form) {
    form.addEventListener('submit', function (e) {
      if (form.dataset.sent === '1') { e.preventDefault(); return; }
      if (typeof form.checkValidity === 'function' && !form.checkValidity()) return;
      form.dataset.sent = '1';
      var btn = form.querySelector('button[type="submit"], button:not([type])');
      if (btn) btn.setAttribute('aria-busy', 'true');
    });
  });

  // Catalogue filters: open on wide screens, folded on phones (no JS = always open)
  var filters = document.querySelector('[data-filters]');
  if (filters && window.matchMedia('(max-width: 900px)').matches && !filters.querySelector('.count')) {
    filters.removeAttribute('open');
  }

  // Listing gallery: thumbnails swap the main photo (links still open the full photo without JS)
  var main = document.getElementById('gallery-main');
  if (main) {
    document.querySelectorAll('[data-gallery]').forEach(function (a, i) {
      a.addEventListener('click', function (e) {
        e.preventDefault();
        main.src = a.dataset.gallery;
        main.width = Number(a.dataset.w) || main.width;
        main.height = Number(a.dataset.h) || main.height;
        main.alt = main.alt.replace(/\d+$/, String(i + 1));
        document.querySelectorAll('[data-gallery][aria-current]').forEach(function (o) { o.removeAttribute('aria-current'); });
        a.setAttribute('aria-current', 'true');
      });
    });
  }

  // Forms with a confirmation (cancel an order, suspend an account): no browser dialog, a second click instead
  document.querySelectorAll('[data-confirm]').forEach(function (btn) {
    btn.addEventListener('click', function (e) {
      if (btn.dataset.armed === '1') return;
      e.preventDefault();
      btn.dataset.armed = '1';
      btn.dataset.label = btn.textContent;
      btn.textContent = btn.dataset.confirm;
      btn.classList.add('is-armed');
      setTimeout(function () {
        btn.dataset.armed = '';
        btn.textContent = btn.dataset.label;
        btn.classList.remove('is-armed');
      }, 4000);
    });
  });

  // If the browser restores the page from cache, re-enable forms
  window.addEventListener('pageshow', function (e) {
    if (!e.persisted) return;
    document.querySelectorAll('form[data-sent]').forEach(function (f) { delete f.dataset.sent; });
    document.querySelectorAll('[aria-busy="true"]').forEach(function (b) { b.removeAttribute('aria-busy'); });
  });
})();
