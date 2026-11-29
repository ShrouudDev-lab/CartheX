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

async function api(path, options = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (auth) headers.Authorization = auth;
  const res = await fetch('/api' + path, { ...options, headers });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const fields = data.fields ? ' ' + Object.entries(data.fields).map(([k, v]) => `${k}: ${v.join(', ')}`).join(' | ') : '';
    throw new Error((data.error || 'Erreur ' + res.status) + fields);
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
    if (!data.results.length) box.textContent = 'Aucune annonce.';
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
  const token = 'Basic ' + btoa(unescape(encodeURIComponent(`${user}:${$('password').value}`)));
  auth = token;
  try {
    const info = await api('/me/');
    if (!info.is_verified_seller) say('Connecté, mais seuls les vendeurs vérifiés peuvent publier.', true);
    me = user; sessionStorage.setItem('auth', auth); sessionStorage.setItem('me', me);
    $('password').value = ''; if (info.is_verified_seller) say('Connecté.'); showSession(); load();
  } catch (e) { auth = null; say('Identifiants incorrects.', true); }
});

$('logout').addEventListener('click', () => {
  auth = me = null; sessionStorage.clear(); showSession(); load(); say('');
});

$('listing-form').addEventListener('submit', async (ev) => {
  ev.preventDefault();
  const id = $('listing-id').value;
  const body = JSON.stringify({
    title: $('title').value, description: $('description').value, category: Number($('category').value),
    condition: $('condition').value, price: $('price').value, city: $('city').value,
  });
  try {
    await api(id ? `/listings/${id}/` : '/listings/', { method: id ? 'PUT' : 'POST', body });
    $('editor').hidden = true; say(id ? 'Annonce modifiée.' : 'Annonce publiée.'); load();
  } catch (e) { say(e.message, true); }
});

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
