const $ = id => document.getElementById(id);
const number = value => Number.isFinite(value) ? value.toLocaleString(undefined, { maximumFractionDigits: 2 }) : '—';
const labels = { normal: 'Normal', attention: 'Needs attention', 'over-capacity': 'Over capacity',
  unconfigured: 'No alert configured', 'awaiting-reading': 'Awaiting reading', 'invalid-model': 'Check model', 'identity-mismatch': 'Check identity' };
let fleet, selectedWarehouse = '', selectedBin = null, dismissedDetail = false, boardKey = '', filterKey = '', refreshing = false;
try { selectedBin = sessionStorage.getItem('smartbin-selected-bin'); } catch {}

function el(tag, text = '', className = '') {
  const node = document.createElement(tag); node.textContent = text; node.className = className; return node;
}
function setText(node, text) { if (node.textContent !== text) node.textContent = text; }
function time(value) { return value && Number.isFinite(Date.parse(value)) ? new Date(value).toLocaleTimeString() : 'No reading yet'; }
function warehouseName(id) { return fleet?.warehouses.find(w => w.id === id)?.name || id; }
function matchesStatus(bin) {
  const status = $('status-filter').value;
  return !status || (status === 'other' ? !['normal', 'attention', 'over-capacity', 'awaiting-reading'].includes(bin.status) : bin.status === status);
}
async function api(path, body) {
  const response = await fetch(path, { signal: AbortSignal.timeout(35000), ...(body ? {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body)
  } : {}) });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || 'The dashboard could not complete the request.');
  return result;
}
function renderFilters() {
  const key = fleet.warehouses.map(w => w.id + w.name).join(',');
  if (filterKey !== key) {
    filterKey = key;
    const items = [{ id: '', name: 'All warehouses' }, ...fleet.warehouses];
    $('warehouse-filters').replaceChildren(...items.map(item => {
      const button = el('button', '', 'warehouse-filter'); button.type = 'button'; button.dataset.warehouse = item.id;
      button.append(el('span', item.name), el('span', '', 'tabular-nums text-sm'));
      button.onclick = () => { selectedWarehouse = item.id; renderOverview(); };
      return button;
    }));
    const previous = $('scenario-warehouse').value;
    $('scenario-warehouse').replaceChildren(new Option('All warehouses', ''), ...fleet.warehouses.map(w => new Option(w.name, w.id)));
    $('scenario-warehouse').value = previous;
    $('warehouse-select').replaceChildren(new Option('All warehouses', ''), ...fleet.warehouses.map(w => new Option(w.name, w.id)));
  }
  $('warehouse-select').value = selectedWarehouse;
  for (const button of $('warehouse-filters').children) {
    button.setAttribute('aria-pressed', String(button.dataset.warehouse === selectedWarehouse));
    setText(button.children[1], String(fleet.bins.filter(b => !button.dataset.warehouse || b.warehouseId === button.dataset.warehouse).length));
  }
}
function renderOverview() {
  if (!fleet) return;
  renderFilters();
  const readings = fleet.bins.filter(b => b.hasReading).length;
  const counts = ['normal', 'attention', 'over-capacity'].map(status => fleet.bins.filter(b => b.status === status).length);
  const awaiting = Math.max(0, fleet.bins.length - readings);
  const summary = [
    { key: 'normal', label: 'Normal', count: counts[0], icon: '✓' },
    { key: 'attention', label: 'Needs Attention', count: counts[1], icon: '!' },
    { key: 'over-capacity', label: 'Over Capacity', count: counts[2], icon: '!' }
  ];
  const summaryText = [readings, fleet.bins.length, ...summary.map(item => item.count), awaiting].join(':');
  if ($('fleet-summary').dataset.summary !== summaryText) {
    const items = summary.map(item => {
      const card = el('div', '', 'summary-stat'); card.dataset.state = item.key;
      const icon = el('span', item.icon, 'summary-state-icon'); icon.setAttribute('aria-hidden', 'true');
      const info = el('div', '', 'summary-stat-info');
      const top = el('div', '', 'summary-stat-top'); top.append(el('span', item.label, 'summary-label'), el('span', item.count + ' / ' + fleet.bins.length, 'summary-fraction'));
      const track = el('div', '', 'summary-track'); const fill = el('span', '', 'summary-fill');
      fill.style.width = fleet.bins.length ? Math.min(100, item.count / fleet.bins.length * 100) + '%' : '0%';
      track.append(fill); info.append(top, track); card.append(icon, info); return card;
    });
    const received = el('p', readings + ' / ' + fleet.bins.length + ' readings received', 'summary-readings');
    if (awaiting) received.append(el('span', awaiting + ' awaiting', 'summary-awaiting'));
    $('fleet-summary').replaceChildren(...items, received); $('fleet-summary').dataset.summary = summaryText;
  }
  const transport = fleet.transport;
  const status = transport?.status;
  $('transport-status').textContent = status?.connected ? 'MQTT subscriber running' : 'MQTT subscriber reconnecting';
  $('read-time').textContent = 'Read from Python backend ' + time(fleet.readAt);
  const groups = fleet.warehouses.filter(w => !selectedWarehouse || w.id === selectedWarehouse).map(w => ({
    ...w, bins: fleet.bins.filter(b => b.warehouseId === w.id && matchesStatus(b))
  })).filter(w => w.bins.length);
  if (selectedBin && !groups.some(w => w.bins.some(bin => bin.id === selectedBin))) selectedBin = null;
  if (!selectedBin && !dismissedDetail) selectedBin = groups[0]?.bins[0]?.id || null;
  try { if (selectedBin) sessionStorage.setItem('smartbin-selected-bin', selectedBin); } catch {}
  const key = selectedBin + '|' + groups.map(w => w.id + ':' + w.bins.map(b => b.id).join(',')).join('|');
  const detailPanel = $('bin-detail');
  if (key !== boardKey || !$('warehouse-board').children.length) {
    boardKey = key;
    $('warehouse-board').replaceChildren(...groups.map(w => {
      const section = el('section', '', 'warehouse-section'); section.dataset.warehouse = w.id;
      const heading = el('div', '', 'warehouse-heading'); const title = el('h2', w.name); title.id = 'heading-' + w.id; section.setAttribute('aria-labelledby', title.id);
      heading.append(title, el('p', '', 'muted tabular-nums')); section.append(heading);
      const focusBin = w.bins.find(bin => bin.id === selectedBin) || w.bins[0];
      const featureRow = el('div', '', 'warehouse-feature-row');
      const feature = el('article', '', 'warehouse-focus'); feature.dataset.bin = focusBin.id;
      const art = el('div', '', 'warehouse-focus-art'); art.append(makeBinArt(focusBin, false));
      const facts = el('div', '', 'warehouse-focus-facts');
      facts.append(el('p', focusBin.id, 'detail-bin-name'));
      const status = el('span', labels[focusBin.status] || focusBin.status, 'detail-status'); status.dataset.state = focusBin.status; facts.append(status);
      const weight = el('p', '', 'detail-weight'); weight.append(document.createTextNode(focusBin.hasReading ? number(focusBin.weightKg) : '—'), el('small', ' / ' + number(focusBin.capacityKg) + ' kg'));
      facts.append(weight, el('p', focusBin.hasReading ? number(focusBin.weightPercent) + '% of rated weight' : 'Awaiting first reading', 'detail-percent'));
      const meter = el('div', '', 'detail-meter'); const fill = el('span'); fill.style.width = (focusBin.hasReading ? Math.min(100, Math.max(0, focusBin.weightPercent)) : 0) + '%'; meter.append(fill); facts.append(meter);
      facts.append(el('p', 'Last received', 'detail-caption'), el('p', focusBin.receivedAt ? new Date(focusBin.receivedAt).toLocaleTimeString() : 'No reading yet', 'detail-time'));
      feature.append(art, facts);
      const allBins = el('section', '', 'warehouse-mini-panel'); allBins.append(el('h3', 'All bins · ' + w.name, 'mini-panel-title'));
      const minis = el('div', '', 'bin-mini-grid');
      for (const bin of w.bins) {
        const button = el('button', '', 'bin-mini'); button.type = 'button'; button.dataset.bin = bin.id; button.dataset.state = bin.status;
        button.setAttribute('aria-controls', 'bin-detail'); button.setAttribute('aria-pressed', String(bin.id === selectedBin));
        button.setAttribute('aria-label', 'Show details for ' + bin.id + ', ' + labels[bin.status]);
        button.append(el('span', bin.id, 'bin-mini-name'), el('span', labels[bin.status] || bin.status, 'bin-mini-status'), makeBinArt(bin, true));
        button.append(el('span', (bin.hasReading ? number(bin.weightKg) : '—') + ' / ' + number(bin.capacityKg) + ' kg', 'bin-mini-weight'));
        button.append(el('span', bin.hasReading ? number(bin.weightPercent) + '% of rated weight' : 'Awaiting reading', 'bin-mini-percent'));
        button.append(el('span', 'Last received ' + time(bin.receivedAt), 'bin-mini-time'));
        button.onclick = () => { selectedBin = bin.id; dismissedDetail = false; try { sessionStorage.setItem('smartbin-selected-bin', bin.id); } catch {} renderOverview(); $('bin-detail').scrollIntoView({ block: 'nearest', behavior: 'smooth' }); };
        minis.append(button);
      }
      allBins.append(minis); featureRow.append(feature, allBins); section.append(featureRow); return section;
    }));
    // The detail panel sits among the warehouse sections. Keep it attached when
    // replacing those sections so later bin selections can still update it.
    if (detailPanel) $('warehouse-board').append(detailPanel);
  }
  for (const group of groups) {
    const section = [...$('warehouse-board').children].find(node => node.dataset.warehouse === group.id);
    const all = fleet.bins.filter(b => b.warehouseId === group.id), valid = all.filter(b => b.hasReading);
    const total = valid.reduce((sum, b) => sum + b.weightKg, 0), capacity = all.reduce((sum, b) => sum + (Number.isFinite(b.capacityKg) ? b.capacityKg : 0), 0);
    section.querySelector('.warehouse-heading p').textContent = valid.length === all.length ? number(total) + ' / ' + number(capacity) + ' kg total' : valid.length + ' / ' + all.length + ' readings available';
    const focusBin = group.bins.find(bin => bin.id === selectedBin) || group.bins[0];
    const focus = section.querySelector('.warehouse-focus');
    focus.dataset.state = focusBin.status;
    focus.querySelector('.warehouse-focus-art').replaceChildren(makeBinArt(focusBin, false));
    focus.querySelector('.detail-bin-name').textContent = focusBin.id;
    const focusStatus = focus.querySelector('.detail-status'); focusStatus.textContent = labels[focusBin.status] || focusBin.status; focusStatus.dataset.state = focusBin.status;
    focus.querySelector('.detail-weight').replaceChildren(document.createTextNode(focusBin.hasReading ? number(focusBin.weightKg) : '—'), el('small', ' / ' + number(focusBin.capacityKg) + ' kg'));
    focus.querySelector('.detail-percent').textContent = focusBin.hasReading ? number(focusBin.weightPercent) + '% of rated weight' : 'Awaiting first reading';
    focus.querySelector('.detail-meter span').style.width = (focusBin.hasReading ? Math.min(100, Math.max(0, focusBin.weightPercent)) : 0) + '%';
    focus.querySelector('.detail-time').textContent = focusBin.receivedAt ? new Date(focusBin.receivedAt).toLocaleTimeString() : 'No reading yet';
    for (const button of section.querySelectorAll('.bin-mini')) {
      const bin = group.bins.find(item => item.id === button.dataset.bin);
      button.dataset.state = bin.status; button.setAttribute('aria-pressed', String(selectedBin === bin.id));
      button.setAttribute('aria-label', 'Show details for ' + bin.id + ', ' + labels[bin.status]);
      button.querySelector('.bin-mini-status').textContent = labels[bin.status] || bin.status;
      button.querySelector('.bin-art').replaceWith(makeBinArt(bin, true));
      button.querySelector('.bin-mini-weight').textContent = (bin.hasReading ? number(bin.weightKg) : '—') + ' / ' + number(bin.capacityKg) + ' kg';
      button.querySelector('.bin-mini-percent').textContent = bin.hasReading ? number(bin.weightPercent) + '% of rated weight' : 'Awaiting reading';
      button.querySelector('.bin-mini-time').textContent = 'Last received ' + time(bin.receivedAt);
    }
  }
  $('empty-state').hidden = groups.length > 0;
  $('empty-state').textContent = fleet.bins.length ? 'No bins match these filters.' : 'No bins found. Check backend/bins.yaml.';
  renderDetail();
  const selectedSection = [...$('warehouse-board').children].find(section => section.dataset.warehouse === fleet.bins.find(bin => bin.id === selectedBin)?.warehouseId);
  (selectedSection || $('warehouse-board')).after($('bin-detail'));
}
function renderDetail() {
  const bin = fleet?.bins.find(b => b.id === selectedBin);
  $('bin-detail').hidden = !bin;
  if (!bin) return;
  $('detail-title').textContent = bin.id + ' · ' + warehouseName(bin.warehouseId);
  const entries = [
    ['Current received weight', bin.hasReading ? number(bin.weightKg) + ' kg' : 'Awaiting valid reading'],
    ['Weight status', labels[bin.status] || bin.status],
    ['Model capacity', number(bin.capacityKg) + ' kg'],
    ['Alert threshold', Number.isFinite(bin.alertThresholdPercent) ? number(bin.capacityKg * bin.alertThresholdPercent / 100) + ' kg (' + number(bin.alertThresholdPercent) + '%)' : 'Not configured'],
    ['Last reading received', bin.receivedAt ? new Date(bin.receivedAt).toLocaleString() : 'None'],
    ['Reading source', bin.source || 'None'],
    ['Configuration', 'backend/bins.yaml'],
    ['Bin record ID', bin.thingId], ['MQTT topic', bin.mqttTopic || 'Not configured'],
    ['Calculation', 'Current weight ÷ configured capacity × 100. Status uses the configured threshold.']
  ];
  const detailIcons = {
    'Current received weight': 'M12 3v3m-6 2h12l2 12H4L6 8Zm0 4h12m-6 0v5',
    'Weight status': 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm-4 9 2.5 2.5L16 9',
    'Model capacity': 'm12 3 8 4.5v9L12 21l-8-4.5v-9L12 3Zm-8 4.5 8 4.5 8-4.5M12 12v9',
    'Alert threshold': 'M12 3 22 20H2L12 3Zm0 6v5m0 3h.01',
    'Last reading received': 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18Zm0 4v5l3 2',
    'Reading source': 'M5 9a10 10 0 0 1 14 0M8 12a6 6 0 0 1 8 0m-5 3h.01M12 18h.01',
    'Bin record ID': 'M4 5h16v14H4zM8 9h8m-8 4h5',
    'MQTT topic': 'M7 7h.01M17 7h.01M12 17h.01M7 7l5 10 5-10M7 7h10',
    'Configuration': 'M6 3h8l4 4v14H6zM14 3v5h5m-9 4h5m-5 4h5',
    'Calculation': 'M7 4h10v16H7zM9 8h6m-6 4h1m3 0h1m-5 4h1m3 0h1'
  };
  const list = el('dl', '', 'detail-list');
  for (const [index, [label, value]] of entries.entries()) {
    const item = el('div', '', 'detail-item' + (index < 4 ? ' detail-item-key detail-item-key-' + index : ''));
    if (label === 'Weight status') item.dataset.state = bin.status;
    if (label === 'MQTT topic' || label === 'Calculation') item.classList.add('detail-item-wide');
    const term = el('dt'), icon = svgEl('svg', { viewBox:'0 0 24 24', class:'detail-icon', 'aria-hidden':'true' });
    icon.append(svgEl('path', { d:detailIcons[label] })); term.append(icon, document.createTextNode(label));
    item.append(term, el('dd', value));
    if (label === 'Current received weight' && bin.hasReading) {
      const meter = el('div', '', 'detail-weight-meter'), fill = el('span');
      fill.style.width = Math.max(0, Math.min(100, bin.weightPercent)) + '%'; meter.append(fill);
      item.append(meter, el('p', number(bin.weightPercent) + '% of rated capacity', 'detail-weight-caption'));
    }
    list.append(item);
  }
  $('detail-body').replaceChildren(list);
}

const svgNs = 'http://www.w3.org/2000/svg';
function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(svgNs, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  return node;
}
function makeBinArt(bin, mini) {
  const svg = svgEl('svg', { viewBox: '0 0 180 250', class: mini ? 'bin-art bin-art-mini' : 'bin-art', 'aria-hidden': 'true' });
  const colors = { normal: '#06e2a0', attention: '#ffb72d', 'over-capacity': '#ff3e5d', 'awaiting-reading': '#4caeff', unconfigured: '#4caeff' };
  const color = colors[bin.status] || '#4caeff';
  const ratio = bin.hasReading ? Math.min(1.2, Math.max(0, bin.weightKg / bin.capacityKg)) : 0;
  const fillHeight = Math.min(104, ratio * 104);
  svg.append(svgEl('ellipse', { cx: 90, cy: 226, rx: 64, ry: 11, fill: color, opacity: .22, filter: 'blur(8px)' }));
  svg.append(svgEl('path', { d: 'M39 35 90 18l51 17-51 18-51-18Z', fill: '#6ca6d8', stroke: '#b7e7ff', 'stroke-width': 3 }));
  svg.append(svgEl('path', { d: 'M39 35v151l51 24V53L39 35Z', fill: '#102a46', stroke: '#83cfff', 'stroke-width': 3, 'fill-opacity': .86 }));
  svg.append(svgEl('path', { d: 'M90 53v157l51-24V35L90 53Z', fill: '#173957', stroke: '#83cfff', 'stroke-width': 3, 'fill-opacity': .76 }));
  svg.append(svgEl('path', { d: 'M47 67v105l37 17V84L47 67Z', fill: '#071a2b', stroke: '#4abaff', 'stroke-width': 2, 'fill-opacity': .82 }));
  svg.append(svgEl('path', { d: 'M96 84v105l37-17V67L96 84Z', fill: '#0a2035', stroke: '#4abaff', 'stroke-width': 2, 'fill-opacity': .82 }));
  if (fillHeight) {
    svg.append(svgEl('path', { d: 'M49 ' + (171-fillHeight) + ' 84 ' + (187-fillHeight) + ' 84 188 49 172Z', fill: color, opacity: .92 }));
    svg.append(svgEl('path', { d: 'M98 ' + (188-fillHeight) + ' 131 ' + (172-fillHeight) + 'v16l-33 16v-16Z', fill: color, opacity: .7 }));
  }
  svg.append(svgEl('path', { d: 'M34 33 90 13l56 20v13l-56 20-56-20V33Z', fill: '#315778', stroke: '#d4f1ff', 'stroke-width': 3 }));
  svg.append(svgEl('path', { d: 'm48 33 42-15 43 15-43 15-42-15Z', fill: '#0c2036', stroke: '#65bcfa', 'stroke-width': 2 }));
  svg.append(svgEl('path', { d: 'M31 190 90 216l59-26v14l-59 29-59-29v-14Z', fill: '#294b68', stroke: '#9bdbff', 'stroke-width': 3 }));
  svg.append(svgEl('path', { d: 'M63 218h54v11H63z', fill: color, opacity: .92 }));
  svg.append(svgEl('path', { d: 'M54 58v117m72-117v117', stroke: '#c5eaff', 'stroke-opacity': .65, 'stroke-width': 2 }));
  return svg;
}

async function refresh() {
  if (refreshing) return; refreshing = true; $('refresh').disabled = true;
  try {
    fleet = await api('/api/fleet'); $('connection-error').hidden = true; renderOverview(); window.syncScenarioFleet?.(fleet);
  } catch (error) {
    $('connection-error').hidden = false;
    $('connection-error').textContent = (fleet ? 'Connection lost. Showing last known values. ' : 'Python backend is unavailable. ') + error.message;
    $('transport-status').textContent = 'Readback unavailable';
  } finally { refreshing = false; $('refresh').disabled = false; }
}
$('refresh').onclick = refresh;
$('status-filter').onchange = renderOverview;
$('warehouse-select').onchange = () => { selectedWarehouse = $('warehouse-select').value; renderOverview(); };
$('close-detail').onclick = () => {
  const previous = selectedBin; selectedBin = null; dismissedDetail = true; renderOverview();
  try { sessionStorage.removeItem('smartbin-selected-bin'); } catch {}
  [...document.querySelectorAll('.bin-mini')].find(button => button.dataset.bin === previous)?.focus();
};
function route() {
  const scenario = location.hash === '#scenarios';
  const start = location.hash === '' || location.hash === '#start';
  $('emulation-start-page').hidden = !start;
  $('scenario-page').hidden = start || !scenario;
  $('overview-page').hidden = start || scenario;
  document.querySelector('.app-header').hidden = start;
  $('overview-link').toggleAttribute('aria-current', !start && !scenario); $('scenario-link').toggleAttribute('aria-current', !start && scenario);
  if (scenario) { $('scenario-link').setAttribute('aria-current', 'page'); window.initializeScenarios?.(); }
  else if (!start) $('overview-link').setAttribute('aria-current', 'page');
}
window.addEventListener('hashchange', route);
route(); void refresh();
setInterval(() => { if (!document.hidden) void refresh(); }, 3000);
