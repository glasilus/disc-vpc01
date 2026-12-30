export function button(label, onClick) {
  const element = document.createElement('button');
  element.textContent = label;
  element.onclick = onClick;
  return element;
}

export function slider(parent, label, min, max, step, onChange) {
  const box = document.createElement('div');
  box.className = 'control';
  const row = document.createElement('div');
  row.className = 'row';
  const title = document.createElement('label');
  title.textContent = label;
  const output = document.createElement('output');
  const input = document.createElement('input');
  input.type = 'range';
  input.min = min;
  input.max = max;
  input.step = step;
  row.append(title, output);
  box.append(row, input);
  parent.append(box);

  let timer;
  let editing = false;
  let lastInput = -Infinity;
  input.onpointerdown = () => {
    editing = true;
    const finish = () => {
      editing = false;
      window.removeEventListener('pointerup', finish);
      window.removeEventListener('pointercancel', finish);
    };
    window.addEventListener('pointerup', finish);
    window.addEventListener('pointercancel', finish);
  };
  input.oninput = () => {
    lastInput = performance.now();
    output.textContent = Number(input.value).toFixed(2);
    if (timer === undefined) {
      timer = setTimeout(() => {
        timer = undefined;
        onChange(Number(input.value));
      }, 40);
    }
  };

  return value => {
    if (editing || timer !== undefined || performance.now() - lastInput < 500) return;
    input.value = value;
    output.textContent = Number(value).toFixed(2);
  };
}

export function selectOptions(element, items, value, onChange) {
  const signature = JSON.stringify(items);
  if (element.dataset.signature !== signature) {
    element.replaceChildren();
    for (const [id, label] of items) {
      const option = document.createElement('option');
      option.value = id;
      option.textContent = label;
      element.append(option);
    }
    element.dataset.signature = signature;
  }
  if (performance.now() - Number(element.dataset.changed ?? -Infinity) > 500) element.value = value;
  element.onchange = () => {
    element.dataset.changed = performance.now();
    onChange(Number(element.value));
  };
}
