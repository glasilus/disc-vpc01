import { command, pollState } from './state.js';
import { button, slider, selectOptions } from './controls.js';

const $ = id => document.getElementById(id);
for (const tab of document.querySelectorAll('[data-tab]')) {
  tab.onclick = () => {
    for (const item of document.querySelectorAll('[data-tab]')) {
      const active = item === tab;
      item.classList.toggle('active', active);
      item.setAttribute('aria-pressed', active);
    }
    for (const panel of document.querySelectorAll('[data-panel]'))
      panel.hidden = panel.dataset.panel !== tab.dataset.tab;
  };
}
let state = {};
let effects = [];

async function send(op, id, value) {
  try {
    await command(op, id, value);
  } catch {
    $('status').textContent = 'Command failed';
  }
}

const master = [
  ['Chaos', 'chaos', 0, 1, 0.01],
  ['Intensity', 'intensity', 0, 1, 0.01],
  ['Cut interval', 'cut', 0.05, 2, 0.01],
  ['Threshold', 'threshold', 0.1, 3, 0.01]
].map(([label, id, min, max, step]) =>
  slider($('master'), label, min, max, step, value => send('param', id, value))
);

const live = {};
const modes = ['Continuous', 'Cut on beat', 'Scrub'].map((label, id) => {
  const item = button(label, () => send('mode', id));
  $('modes').append(item);
  return item;
});
for (const [id, action] of [
  ['audioStart', () => send('audio_run', 0, true)],
  ['audioStop', () => send('audio_run', 0, false)],
  ['audioRefresh', () => send('audio_refresh')],
  ['outputOpen', () => send('output_open', Number($('monitor').value))],
  ['outputClose', () => send('output_close')],
  ['mirrorH', () => send('mirror_h', 0, !state.mirror_h)],
  ['mirrorV', () => send('mirror_v', 0, !state.mirror_v)]
]) $(id).onclick = action;
for (const [label, op] of [['Freeze', 'freeze'], ['Blackout', 'blackout'], ['Tap tempo', 'tap']]) {
  live[op] = button(label, () => send(op));
  $('live').append(live[op]);
}

const camera = [
  ['Tolerance', 'camera_tolerance', 90],
  ['Softness', 'camera_softness', 30]
].map(([label, id, max]) =>
  slider($('camera'), label, 0, max, 1, value => send('param', id, value))
);

const color = document.createElement('input');
color.type = 'color';
color.setAttribute('aria-label', 'Camera key color');
const colorLabel = document.createElement('label');
colorLabel.className = 'color-control';
colorLabel.append('Key color', color);
let colorChanged = -Infinity;
color.onchange = () => {
  colorChanged = performance.now();
  send('camera_color', 0, color.value);
};
$('camera').append(colorLabel);

function updateScenes(s) {
  const signature = JSON.stringify(s.scenes);
  if ($('scenes').dataset.signature !== signature) {
    $('scenes').replaceChildren();
    s.scenes.forEach((name, i) => {
      const item = button(name || String(i + 1), () => send('scene', i));
      item.disabled = !name;
      $('scenes').append(item);
    });
    $('scenes').dataset.signature = signature;
  }
  [...$('scenes').children].forEach((item, i) => item.classList.toggle('active', s.scene === i));
}

function filterEffects() {
  const query = $('search').value.toLowerCase();
  effects.forEach(({ row, toggle }) => {
    row.hidden = !toggle.textContent.toLowerCase().includes(query);
  });
}
$('search').oninput = filterEffects;

function updateEffects(s) {
  const signature = JSON.stringify(s.effects.map(effect => effect.name));
  if ($('effects').dataset.signature !== signature) {
    $('effects').replaceChildren();
    effects = s.effects.map((effect, i) => {
      const row = document.createElement('div');
      row.className = 'effect';
      const toggle = button(effect.name, () => send('fx', i, !state.effects[i].enabled));
      row.append(toggle);
      const intensity = slider(row, 'Intensity', 0, 1, 0.01, value => send('fx_level', i, value));
      const delay = effect.key === 'fx_motion_echo' || effect.key === 'fx_slit_scan'
        ? slider(row, 'Delay (s)', 0.1, 0.8, 0.01, value => send('fx_delay', i, value)) : null;
      const options = {};
      if (effect.key === 'fx_posterize' || effect.key === 'fx_spectrum') {
        options.variant = document.createElement('select');
        options.variant.setAttribute('aria-label', effect.key === 'fx_posterize' ? 'Posterize mode' : 'Spectrum shape');
        row.append(options.variant);
      }
      if (effect.key === 'fx_spectrum') {
        options.palette = document.createElement('select');
        options.palette.setAttribute('aria-label', 'Spectrum palette');
        row.append(options.palette);
      }
      $('effects').append(row);
      return { row, toggle, intensity, delay, options };
    });
    $('effects').dataset.signature = signature;
    filterEffects();
  }
  effects.forEach(({ toggle, intensity, delay, options }, i) => {
    toggle.classList.toggle('active', s.effects[i].enabled);
    intensity(s.effects[i].intensity);
    if (delay) delay(s.effects[i].delay);
    if (options.variant) {
      const items = s.effects[i].key === 'fx_posterize'
        ? [[0, 'Off'], [1, 'Quantize'], [2, 'Dither'], [3, 'Quantize + Dither']]
        : [[0, 'Bars'], [1, 'Radial']];
      selectOptions(options.variant, items, s.effects[i].variant, value => send('fx_variant', i, value));
    }
    if (options.palette)
      selectOptions(options.palette, [[0, 'Neutral'], [1, 'Warm'], [2, 'Cool']],
        s.effects[i].palette, value => send('fx_palette', i, value));
  });
}

const sourceRows = new Map();
$('sourceAuto').onclick = () => send('source_auto');

function updateSources(s) {
  const list = $('sources');
  const ids = new Set(s.sources.map(source => source.id));
  for (const [id, row] of sourceRows) {
    if (!ids.has(id)) {
      row.element.remove();
      sourceRows.delete(id);
    }
  }
  s.sources.forEach((source, index) => {
    let row = sourceRows.get(source.id);
    if (!row) {
      const id = source.id;
      const current = () => state.sources.find(item => item.id === id);
      const element = document.createElement('div');
      element.className = 'source';
      const name = document.createElement('span');
      name.className = 'source-name';
      const solo = button('Solo', () => send('source_solo', id));
      const mute = button('M', () => send('source_mute', id));
      mute.setAttribute('aria-label', 'Mute');
      const up = button('↑', () => send('source_move', id, -1));
      up.setAttribute('aria-label', 'Move up');
      const down = button('↓', () => send('source_move', id, 1));
      down.setAttribute('aria-label', 'Move down');
      const remove = button('×', () => {
        if (confirm(`Remove ${current()?.name ?? 'source'}?`)) send('source_remove', id);
      });
      remove.setAttribute('aria-label', 'Remove');
      element.append(name, solo, mute, up, down, remove);
      row = { element, name, solo, mute, up, down };
      sourceRows.set(id, row);
    }
    row.name.textContent = `${index + 1}. ${source.name}`;
    row.solo.classList.toggle('active', source.solo);
    row.solo.setAttribute('aria-pressed', source.solo);
    row.mute.classList.toggle('active', source.muted);
    row.mute.setAttribute('aria-pressed', source.muted);
    row.up.disabled = index === 0;
    row.down.disabled = index === s.sources.length - 1;
    if (list.children[index] !== row.element) list.insertBefore(row.element, list.children[index] ?? null);
  });
  $('sourceAuto').classList.toggle('active', !s.sources.some(source => source.solo));
}

function render(s) {
  if (!s.params) return;
  state = s;
  modes.forEach((item, id) => {
    item.classList.toggle('active', s.cut_mode === id);
    item.setAttribute('aria-pressed', s.cut_mode === id);
  });
  live.freeze.classList.toggle('active', s.freeze);
  live.blackout.classList.toggle('active', s.blackout);
  master.forEach((update, i) => update(s.params[i]));
  camera[0](s.camera_tolerance);
  camera[1](s.camera_softness);
  selectOptions($('cameraMode'), [[0, 'None'], [1, 'Dominant'], [2, 'Secondary'], [3, 'Manual']],
    s.camera_mode, id => send('camera_mode', id));
  $('camera').hidden = s.camera_mode === 0;
  colorLabel.hidden = s.camera_mode !== 3;
  if (performance.now() - colorChanged > 500) color.value = s.camera_color;

  updateSources(s);
  selectOptions($('audioDevice'), [[-1, 'Default'], ...s.audio_devices], s.audio_device,
    id => send('audio_device', id));
  $('audioStart').disabled = s.audio_running;
  $('audioStop').disabled = !s.audio_running;
  $('audioRefresh').disabled = s.audio_running;
  $('audioError').textContent = s.audio_error;
  selectOptions($('monitor'), s.monitors, s.monitor, id => send('output_monitor', id));
  $('outputOpen').disabled = !s.monitors.length;
  $('outputClose').disabled = !s.output_open;
  $('mirrorH').classList.toggle('active', s.mirror_h);
  $('mirrorV').classList.toggle('active', s.mirror_v);
  selectOptions($('presets'), [[-1, 'Select preset'], ...s.presets.map((name, i) => [i, name])],
    -1, id => { if (id >= 0) send('preset', id); });
  selectOptions($('cameraDevice'), [[-1, 'Off'], ...s.cameras], s.camera_device,
    id => send('camera_device', id));
  updateScenes(s);
  updateEffects(s);
}

pollState(render, connected => {
  $('status').textContent = connected ? 'Connected' : 'Disconnected';
});
