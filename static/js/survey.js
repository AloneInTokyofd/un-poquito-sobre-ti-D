'use strict';
const $ = (id) => document.getElementById(id);
let state, index = 0, colors = [], busy = false;
const palette = [['Rosa', '#f2b6c4'], ['Lavanda', '#cfc2ec'], ['Azul cielo', '#b8d6e8'], ['Verde salvia', '#c2d4bc'], ['Amarillo', '#f8dfa0'], ['Crema', '#f5e8d3'], ['Blanco', '#ffffff'], ['Negro', '#484346']];
const total = () => state.questions.length;
function showError(message) { $('error').textContent = message; $('error').hidden = false; }
function clearError() { $('error').hidden = true; }
async function api(path, method = 'GET', body) {
  const response = await fetch(path, { method, credentials: 'same-origin', headers: { 'Content-Type': 'application/json', ...(state ? {'X-CSRF-Token': state.csrf} : {}) }, ...(body !== undefined ? { body: JSON.stringify(body) } : {}) });
  if (!(response.headers.get('Content-Type') || '').includes('application/json')) {
    throw new Error('No pudimos conectar con tus preguntitas. Vuelve a intentarlo en un momento.');
  }
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'No se pudo guardar. Inténtalo de nuevo.');
  return result;
}
function lock(value) {
  busy = value;
  document.querySelectorAll('#answer-form button, #answer-form input, #answer-form textarea, #start, #confirm-delete').forEach(b => b.disabled = value);
  $('paper').setAttribute('aria-busy', String(value));
}
function setScreen(id) {
  ['welcome','survey','finished','loading'].forEach(s => $(s).hidden = s !== id);
  $('paper').setAttribute('aria-busy', 'false');
}
function render(focus = true) {
  clearError();
  if (state.position === -1) { setScreen('welcome'); return; }
  if (state.position === total()) { setScreen('finished'); if(focus) $('finished-message').focus(); return; }
  index = state.position;
  const q = state.questions[index];
  const a = state.responses[q.key]?.answer || {};
  setScreen('survey');
  $('question-count').textContent = `Preguntita ${index + 1} de ${total()}`;
  $('progress-track').setAttribute('aria-valuemax', String(total()));
  $('progress-track').setAttribute('aria-valuenow', String(index));
  $('progress-fill').style.width = `${index / total() * 100}%`;
  document.querySelector('.progress-heart').style.left = `${index / total() * 100}%`;
  $('category').textContent = q.title.toUpperCase();
  $('question-cat').src = `/static/images/cats/${q.cat_image || q.cat + '.svg'}?v=cheeks-reference-2`;
  $('question-cat').classList.toggle('is-raster', Boolean(q.cat_image));
  $('question-cat').dataset.art = q.cat_image || '';
  $('question-text').textContent = q.text;
  $('hint').textContent = q.hint;
  $('answer').value = a.text || '';
  $('counter').textContent = `${$('answer').value.length} / 4000`;
  $('music-field').hidden = q.kind !== 'music';
  $('music-links').value = (a.links || []).join('\n');
  $('color-picker').hidden = q.kind !== 'colors';
  $('custom-color').value = '';
  colors = [...(a.colors || [])];
  renderColors();
  $('list-field').hidden = !['list','music'].includes(q.kind);
  $('list-label').textContent = q.list_label || 'Títulos';
  if(['list','music'].includes(q.kind)) renderList($('list-items'), a.items || (a.text ? [a.text] : []), q.list_label || 'Título');
  $('text-field').hidden = ['list','music'].includes(q.kind) || Boolean(q.followup);
  $('followup-field').hidden = true;
  $('followup-answer').value = '';
  $('followup-list').replaceChildren();
  $('choice-options').replaceChildren();
  (q.options || []).forEach(option => {
    const button = document.createElement('button'); button.type = 'button'; button.className = 'choice-label';
    button.dataset.choice = option; button.textContent = option;
    button.setAttribute('aria-pressed', String((a.choices || []).includes(option)));
    button.addEventListener('click', () => {
      const wasSelected = button.getAttribute('aria-pressed') === 'true';
      if(q.kind === 'single') $('choice-options').querySelectorAll('button').forEach(other => other.setAttribute('aria-pressed','false'));
      button.setAttribute('aria-pressed', String(q.kind === 'single' || !wasSelected));
      if(q.followup) {
        if(option === 'No') {
          $('followup-answer').value = ''; $('followup-list').replaceChildren();
          $('followup-field').hidden = true;
          move(index + 1, true);
        } else showFollowup(q);
      }
    });
    $('choice-options').append(button);
  });
  $('choice-options').hidden = !q.options;
  if(q.followup) showFollowup(q, a.followup?.[q.followup.key]);
  $('answer-label').textContent = ['single','multi','colors'].includes(q.kind) ? '¿Quieres añadir algo? (opcional)' : 'Te leo ♡';
  $('back').disabled = index === 0;
  $('next').textContent = index === total() - 1 ? 'Guardar y terminar ♡' : 'Guardar y seguir ♡';
  $('skip').textContent = state.responses[q.key] ? 'Continuar' : 'Saltar';
  $('save-note').textContent = 'Solo se guarda lo que confirmas al avanzar.';
  // Reiniciar una transición breve sin desplazar la página al recargar.
  $('survey').style.animation = 'none';
  void $('survey').offsetWidth;
  $('survey').style.animation = '';
  if (focus) { $('question-text').focus({preventScroll: true}); window.scrollTo({top: 0, behavior: 'instant'}); }
}
function selectedChoices() {
  return [...$('choice-options').querySelectorAll('button[aria-pressed=true]')].map(button => button.dataset.choice);
}
function listValues(container) {
  return [...container.querySelectorAll('input')].map(input => input.value.trim()).filter(Boolean);
}
function addListRow(container, value = '', label = 'Título', focus = false) {
  if(container.children.length >= 20) { showError('Puedes añadir hasta 20 títulos.'); return; }
  const row = document.createElement('div'); row.className = 'list-row';
  const input = document.createElement('input'); input.type = 'text'; input.maxLength = 200;
  input.value = value; input.placeholder = label; input.setAttribute('aria-label', label);
  input.autocomplete = 'off';
  const remove = document.createElement('button'); remove.type = 'button'; remove.className = 'small-button';
  remove.textContent = 'Quitar'; remove.setAttribute('aria-label', 'Quitar este título');
  remove.addEventListener('click', () => {
    row.remove();
    if(!container.children.length) addListRow(container, '', label, true);
    else container.querySelector('input').focus();
  });
  row.append(input, remove); container.append(row); if(focus) input.focus();
}
function renderList(container, values, label) {
  container.replaceChildren();
  (values.length ? values : ['']).forEach(value => addListRow(container, value, label));
}
function showFollowup(q, answer) {
  const yes = selectedChoices()[0] === 'Sí';
  $('followup-field').hidden = !yes;
  if(!yes) return;
  $('followup-title').textContent = q.followup.text;
  const list = q.followup.kind === 'list';
  $('followup-list').hidden = !list; $('add-followup-item').hidden = !list;
  $('followup-answer').hidden = list;
  if(list && !$('followup-list').children.length) renderList($('followup-list'), answer?.items || [], q.followup.list_label);
  if(!list && answer) $('followup-answer').value = answer.text || '';
}
function renderColors() {
  $('swatches').replaceChildren();
  palette.forEach(([name, hex]) => {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'swatch'; b.style.backgroundColor = hex; b.title = name; b.setAttribute('aria-label', name); b.setAttribute('aria-pressed', String(colors.includes(name))); b.addEventListener('click', () => toggleColor(name)); $('swatches').append(b);
  });
  $('selected-colors').replaceChildren();
  colors.forEach(name => {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'color-chip'; b.textContent = `${name} ×`; b.setAttribute('aria-label', `Quitar ${name}`); b.addEventListener('click', () => toggleColor(name)); $('selected-colors').append(b);
  });
}
function toggleColor(name) {
  clearError();
  if (colors.includes(name)) colors = colors.filter(c => c !== name);
  else if (colors.length < 3) colors.push(name);
  else { showError('Elige hasta tres colores. Puedes quitar uno para poner otro ♡'); return; }
  renderColors();
}
function addCustomColor() {
  const value = $('custom-color').value.trim();
  if (value) { toggleColor(value); if(colors.includes(value)) $('custom-color').value = ''; }
}
async function move(position, save = false) {
  if (busy) return;
  clearError();
  const q = state.questions[index];
  let answer;
  if (save) {
    answer = {text: $('text-field').hidden ? '' : $('answer').value.trim()};
    if(['list','music'].includes(q.kind)) answer.items = listValues($('list-items'));
    if(q.kind === 'music') {
      answer.links = $('music-links').value.split(/\n/).map(s => s.trim()).filter(Boolean);
      if(answer.links.length > 5) { showError('Puedes añadir hasta cinco enlaces.'); return; }
      for(const link of answer.links) {
        try { const u = new URL(link); if (u.protocol !== 'https:' || !['open.spotify.com','spotify.com','www.spotify.com','youtube.com','www.youtube.com','m.youtube.com','youtu.be','music.youtube.com'].includes(u.hostname) || u.username || u.password) throw new Error(); }
        catch { showError('Usa enlaces completos HTTPS de Spotify o YouTube.'); return; }
      }
    }
    if(q.kind === 'colors') {
      const pending = $('custom-color').value.trim();
      if(pending && !colors.includes(pending)) {
        if(colors.length >= 3) { showError('Ya elegiste tres colores. Quita uno antes de añadir otro.'); return; }
        colors.push(pending);
      }
      answer.colors = [...colors];
    }
    if(q.options) answer.choices = selectedChoices();
    if(q.followup && answer.choices?.[0] === 'Sí') {
      answer.followup = {[q.followup.key]: q.followup.kind === 'list'
        ? {text:'',items:listValues($('followup-list'))} : {text:$('followup-answer').value.trim()}};
    }
  }
  lock(true);
  try {
    if(save) {
      await api(`/api/answers/${q.id}`, 'PUT', {answer, position});
      state.responses[q.key] = { answer };
    } else await api('/api/progress', 'POST', {position});
    state.position = position;
    render();
  } catch(error) { showError(`No pudimos confirmar el cambio. ${error.message} Tu texto sigue aquí.`); }
  finally {
    lock(false);
    if(state.position >= 0 && state.position < total()) $('back').disabled = state.position === 0;
    if(state.position === total()) $('finished-message').focus({preventScroll:true});
  }
}
async function load() {
  $('retry').hidden = true;
  clearError();
  try { state = await api('/api/state'); render(false); }
  catch(error) { $('loading').hidden = true; showError(`No pudimos abrir tus preguntitas. ${error.message}`); $('retry').hidden = false; }
  finally { $('paper').setAttribute('aria-busy','false'); }
}
$('add-list-item').addEventListener('click', () => addListRow($('list-items'), '', state.questions[index].list_label, true));
$('add-followup-item').addEventListener('click', () => addListRow($('followup-list'), '', 'Videojuego', true));
$('start').addEventListener('click', () => move(0));
$('answer-form').addEventListener('submit', event => { event.preventDefault(); move(index + 1, true); });
$('back').addEventListener('click', () => move(index - 1));
$('skip').addEventListener('click', () => move(index + 1));
$('answer').addEventListener('input', () => $('counter').textContent = `${$('answer').value.length} / 4000`);
$('add-color').addEventListener('click', addCustomColor);
$('custom-color').addEventListener('keydown', event => { if(event.key === 'Enter') { event.preventDefault(); addCustomColor(); } });
$('close-privacy').addEventListener('click', () => $('privacy-dialog').close());
$('delete-responses').addEventListener('click', () => { $('privacy-dialog').close(); $('delete-dialog').showModal(); });
$('cancel-delete').addEventListener('click', () => $('delete-dialog').close());
$('confirm-delete').addEventListener('click', async () => {
  if(busy) return;
  lock(true);
  try { await api('/api/answers', 'DELETE'); $('delete-dialog').close(); await load(); }
  catch(error) { $('delete-dialog').close(); showError(error.message); }
  finally { lock(false); }
});
$('retry').addEventListener('click', load);
// No localStorage, analítica ni autoguardado de borradores.
load();
