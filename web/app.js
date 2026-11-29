'use strict';
const $ = (id) => document.getElementById(id);
let auth = sessionStorage.getItem('auth');   // "Basic <base64>" kept for the browser tab only
let me = sessionStorage.getItem('me');
let meta = null;

function say(text, bad) {
  const el = $('message');
  el.textContent = text || '';
  el.className = bad ? 'error' : '';
}

const STATUS_MESSAGES = {
  400: 'Certaines informations sont invalides.',
  401: 'Identifiants refusés. Reconnectez-vous.',
  403: 'Seuls les vendeurs vérifiés peuvent publier.',
  404: 'Annonce introuvable.',
  409: 'Action impossible : cette annonce est réservée, vendue ou liée à une commande.',
  429: 'Limite quotidienne d’annonces atteinte. Réessayez demain.',
};

// Rules shown to the seller before the request is sent; the server stays the real judge.
const RULES = {
  title: (v) => (v.length < 4 ? 'Titre trop court (4 caractères minimum).' : ''),
  description: (v) => (v.length < 15 ? 'Décrivez l’article (15 caractères minimum).' : ''),
  category: (v) => (v ? '' : 'Choisissez une catégorie.'),
  condition: (v) => (v ? '' : 'Choisissez un état.'),
  price: (v) => {
    const n = Number(v);
    if (!v || !(n >= 1 && n <= 500000)) return 'Entrez un prix entre 1 et 500 000 DT.';
    return /^\d+(\.\d{1,3})?$/.test(v) ? '' : '3 décimales maximum.';
  },
  city: (v) => (v ? '' : 'Choisissez un gouvernorat.'),
};

function setError(id, text) {
  $(id + '-error').textContent = text;
  $(id).setAttribute('aria-invalid', text ? 'true' : 'false');
}

function clearErrors() {
  Object.keys(RULES).forEach((id) => setError(id, ''));
  $('form-error').textContent = '';
}

function validate() {
  let first = null;
  for (const [id, rule] of Object.entries(RULES)) {
    const text = rule($(id).value.trim());
    setError(id, text);
    if (text && !first) first = id;
  }
  if (first) $(first).focus();
  return !first;
}

function countDescription() {
  $('description-count').textContent = `${$('description').value.length} / 2000`;
}

async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (auth) headers.Authorization = auth;
  let res;
  try {
    res = await fetch('/api' + path, { ...options, headers });
  } catch {
    throw new Error('Connexion au serveur impossible. Vérifiez votre réseau.');
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const error = new Error(STATUS_MESSAGES[res.status] || `Erreur du serveur (${res.status}). Réessayez.`);
    error.status = res.status;
    error.fields = data.fields;
    throw error;
  }
  return data;
}

function fill(select, items) {
  select.replaceChildren(...items.map(([value, label]) => new Option(label, value)));
}

function card(l) {
  const div = document.createElement('article');
  const h = document.createElement('h3'); h.textContent = l.title;
  const price = document.createElement('p'); price.className = 'price'; price.textContent = `${l.price} DT`;
  const meta_ = document.createElement('p'); meta_.className = 'meta';
  meta_.textContent = `${l.category.name} · ${l.condition_label} · ${l.city} · par ${l.seller}`;
  const desc = document.createElement('p'); desc.textContent = l.description;
  div.append(h, price, meta_, desc);
  if (me && l.seller === me) {
    const row = document.createElement('div'); row.className = 'row';
    const edit = document.createElement('button'); edit.textContent = 'Modifier';
    edit.addEventListener('click', () => openEditor(l));
    const del = document.createElement('button'); del.textContent = 'Supprimer'; del.className = 'danger';
    del.addEventListener('click', () => remove(l));
    row.append(edit, del); div.append(row);
  }
  return div;
}

async function load() {
  try {
    const q = encodeURIComponent($('search').value.trim());
    const data = await api('/listings/' + (q ? `?q=${q}` : ''));
    const box = $('listings');
    box.replaceChildren(...data.results.map(card));
    if (!data.results.length) {
      const empty = document.createElement('p');
      empty.className = 'empty';
      empty.textContent = q ? 'Aucune annonce ne correspond à votre recherche.' : 'Aucune annonce pour le moment.';
      box.append(empty);
    }
  } catch (e) { say(e.message, true); }
}

function openEditor(l) {
  $('editor').hidden = false;
  $('editor-title').textContent = l ? 'Modifier l’annonce' : 'Publier une annonce';
  $('listing-id').value = l ? l.id : '';
  $('title').value = l ? l.title : '';
  $('description').value = l ? l.description : '';
  $('category').value = l ? l.category.id : $('category').options[0].value;
  $('condition').value = l ? l.condition : $('condition').options[0].value;
  $('price').value = l ? l.price : '';
  $('city').value = l ? l.city : 'Gafsa';
  clearErrors();
  countDescription();
  $('title').focus();
}

async function remove(l) {
  if (!confirm(`Supprimer « ${l.title} » ?`)) return;
  try { await api(`/listings/${l.id}/`, { method: 'DELETE' }); say('Annonce supprimée.'); load(); }
  catch (e) { say(e.message, true); }
}

function showSession() {
  $('login-form').hidden = !!me;
  $('whoami').hidden = !me; $('logout').hidden = !me; $('new').hidden = !me;
  $('whoami').textContent = me ? `Connecté : ${me}` : '';
  if (!me) $('editor').hidden = true;
}

$('login-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const user = $('username').value.trim();
  if (!user || !$('password').value) { say('Entrez votre identifiant et votre mot de passe.', true); return; }
  const token = 'Basic ' + btoa(unescape(encodeURIComponent(`${user}:${$('password').value}`)));
  auth = token;
  try {
    const info = await api('/me/');
    if (!info.is_verified_seller) say('Connecté, mais seuls les vendeurs vérifiés peuvent publier.', true);
    me = user; sessionStorage.setItem('auth', auth); sessionStorage.setItem('me', me);
    $('password').value = ''; if (info.is_verified_seller) say('Connecté.'); showSession(); load();
  } catch (e) { auth = null; say(e.status === 401 ? 'Identifiants incorrects.' : e.message, true); }
});

$('logout').addEventListener('click', () => {
  auth = me = null; sessionStorage.clear(); showSession(); load(); say('');
});

$('listing-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const id = $('listing-id').value;
  clearErrors();
  if (!validate()) return;
  const body = JSON.stringify({
    title: $('title').value.trim(), description: $('description').value.trim(),
    category: Number($('category').value), condition: $('condition').value,
    price: $('price').value, city: $('city').value,
  });
  $('save').disabled = true;   // no double publication on a double click
  try {
    await api(id ? `/listings/${id}/` : '/listings/', { method: id ? 'PUT' : 'POST', body });
    $('editor').hidden = true; say(id ? 'Annonce modifiée.' : 'Annonce publiée.'); load();
  } catch (e) {
    for (const [field, messages] of Object.entries(e.fields || {})) {
      if (field in RULES) setError(field, messages.join(' '));
    }
    $('form-error').textContent = e.message;
  } finally {
    $('save').disabled = false;
  }
});

for (const id of Object.keys(RULES)) $(id).addEventListener('input', () => setError(id, ''));
$('description').addEventListener('input', countDescription);
$('cancel').addEventListener('click', () => { $('editor').hidden = true; });
$('new').addEventListener('click', () => openEditor(null));
$('search').addEventListener('input', () => { clearTimeout($('search')._t); $('search')._t = setTimeout(load, 250); });

(async () => {
  try {
    meta = await api('/categories/');
    fill($('category'), meta.results.map((c) => [c.id, c.name]));
    fill($('condition'), meta.conditions.map((c) => [c.value, c.label]));
    fill($('city'), meta.cities.map((c) => [c, c]));
  } catch (e) { say('API injoignable : ' + e.message, true); }
  showSession(); load();
})();
