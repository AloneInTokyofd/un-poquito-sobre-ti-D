'use strict';
const $ = (id) => document.getElementById(id);
let state, index = 0, colors = [], busy = false;
const palette = [['Rosa', '#f2b6c4'], ['Lavanda', '#cfc2ec'], ['Azul cielo', '#b8d6e8'], ['Verde salvia', '#c2d4bc'], ['Amarillo', '#f8dfa0'], ['Crema', '#f5e8d3'], ['Blanco', '#ffffff'], ['Negro', '#484346']];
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
  document.querySelectorAll('#answer-form button, #start, #review, #confirm-delete').forEach(b => b.disabled = value);
  $('paper').setAttribute('aria-busy', String(value));
}
function setScreen(id) {
  ['welcome','survey','finished','loading'].forEach(s => $(s).hidden = s !== id);
  $('paper').setAttribute('aria-busy', 'false');
}
function render(focus = true) {
  clearError();
  if (state.position === -1) { setScreen('welcome'); return; }
  if (state.position === 20) { setScreen('finished'); if(focus) $('review').focus(); return; }
  index = state.position;
  const q = state.questions[index];
  const a = state.responses[q.key]?.answer || {};
  setScreen('survey');
  $('question-count').textContent = `Preguntita ${index + 1} de 20`;
  $('progress-track').setAttribute('aria-valuenow', String(index));
  $('progress-fill').style.width = `${index / 20 * 100}%`;
  document.querySelector('.progress-heart').style.left = `${index / 20 * 100}%`;
  $('category').textContent = q.title.toUpperCase();
  $('question-cat').src = `/static/images/cats/${q.cat_image || q.cat + '.svg'}`;
  $('question-cat').classList.toggle('is-raster', Boolean(q.cat_image));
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
  $('choice-options').replaceChildren();
  (q.options || []).forEach(option => {
    const label = document.createElement('label'); label.className = 'choice-label';
    const input = document.createElement('input'); input.type = q.kind === 'single' ? 'radio' : 'checkbox'; input.name = 'choice'; input.value = option; input.checked = (a.choices || []).includes(option);
    label.append(input, document.createTextNode(option)); $('choice-options').append(label);
  });
  $('choice-options').hidden = !q.options;
  $('answer-label').textContent = ['single','multi','colors'].includes(q.kind) ? '¿Quieres añadir algo? (opcional)' : 'Te leo ♡';
  $('back').disabled = index === 0;
  $('next').textContent = index === 19 ? 'Guardar y terminar ♡' : 'Guardar y seguir ♡';
  $('skip').textContent = state.responses[q.key] ? 'Continuar sin cambiar esta respuesta' : 'Prefiero saltar esta';
  $('save-note').textContent = 'Solo se guarda lo que confirmas al avanzar.';
  // Reiniciar una transición breve sin desplazar la página al recargar.
  $('survey').style.animation = 'none';
  void $('survey').offsetWidth;
  $('survey').style.animation = ''; 
  if (focus) { $('question-text').focus({preventScroll: true}); window.scrollTo({top: 0, behavior: 'instant'}); }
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
    answer = {text: $('answer').value.trim()};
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
    if(q.options) answer.choices = [...document.querySelectorAll('input[name=choice]:checked')].map(input => input.value);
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
    if(state.position >= 0 && state.position < 20) $('back').disabled = state.position === 0;
    if(state.position === 20) $('review').focus({preventScroll:true});
  }
}
async function load() {
  $('retry').hidden = true;
  clearError();
  try { state = await api('/api/state'); render(false); }
  catch(error) { $('loading').hidden = true; showError(`No pudimos abrir tus preguntitas. ${error.message}`); $('retry').hidden = false; }
  finally { $('paper').setAttribute('aria-busy','false'); }
}
$('start').addEventListener('click', () => move(0));
$('answer-form').addEventListener('submit', event => { event.preventDefault(); move(index + 1, true); });
$('back').addEventListener('click', () => move(index - 1));
$('skip').addEventListener('click', () => move(index + 1));
$('review').addEventListener('click', () => move(0));
$('answer').addEventListener('input', () => $('counter').textContent = `${$('answer').value.length} / 4000`);
$('add-color').addEventListener('click', addCustomColor);
$('custom-color').addEventListener('keydown', event => { if(event.key === 'Enter') { event.preventDefault(); addCustomColor(); } });
$('privacy').addEventListener('click', () => $('privacy-dialog').showModal());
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
