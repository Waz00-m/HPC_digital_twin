(() => {
  const settings = new Map();
  let currentFleet, lastResult, busy = false, launchingFromStart = false, formKey = '', initialized = false;
  const selectedBins = () => currentFleet?.bins.filter(bin => !$('scenario-warehouse').value || bin.warehouseId === $('scenario-warehouse').value) || [];
  function message(text, error = false) { $('scenario-feedback').textContent = text; $('scenario-feedback').dataset.error = error; }
  function stale() { if (lastResult) $('result-stale').hidden = false; }
  function remember() {
    for (const row of $('bin-configs').children) {
      const value = settings.get(row.dataset.bin);
      for (const input of row.querySelectorAll('[data-field]')) value[input.dataset.field] = input.tagName === 'SELECT' ? input.value : input.valueAsNumber;
    }
  }
  function inputField(bin, key, title, options = null) {
    const label = el('label', title, 'field');
    const control = document.createElement(options ? 'select' : 'input');
    control.className = options ? 'select' : 'input'; control.dataset.field = key;
    control.id = 'setting-' + bin.id + '-' + key;
    if (options) for (const [value, text] of options) control.append(new Option(text, value));
    else {
      control.type = 'number'; control.required = true;
      control.min = key === 'rateKgPerMinute' ? '0' : key === 'serviceMinutes' ? '0.25' : '1';
      control.max = key === 'rateKgPerMinute' ? '10000' : key === 'serviceMinutes' ? '60' : '99';
      control.step = key === 'alertPercent' ? '1' : key === 'serviceMinutes' ? '0.25' : '0.001';
    }
    control.value = settings.get(bin.id)[key]; label.append(control);
    control.setAttribute('aria-label', bin.id + ' ' + title);
    if (key === 'mode') control.onchange = () => {
      const row = control.closest('[data-bin]'); row.querySelector('[data-field="alertPercent"]').value = control.value === 'inventory' ? 20 : (bin.alertThresholdPercent || 85);
      remember(); stale();
    };
    return label;
  }
  function renderSettings(force = false) {
    const bins = selectedBins(), key = bins.map(b => b.id).join('|');
    if (!force && key === formKey) return;
    remember(); formKey = key;
    $('bin-config-count').textContent = '· ' + bins.length;
    $('bin-configs').replaceChildren(...bins.map(bin => {
      const row = el('fieldset', '', 'bin-assumption'); row.dataset.bin = bin.id;
      row.append(el('legend', bin.id + ' · ' + warehouseName(bin.warehouseId) + ' · ' + number(bin.capacityKg) + ' kg'));
      const grid = el('div', '', 'bin-assumption-fields');
      grid.append(inputField(bin, 'mode', 'Purpose', [['collection', 'Collection'], ['inventory', 'Inventory']]),
        inputField(bin, 'rateKgPerMinute', 'Demand (kg/min)'), inputField(bin, 'alertPercent', 'Alert (%)'), inputField(bin, 'serviceMinutes', 'Service (min)'));
      row.append(grid); return row;
    }));
    $('preview').disabled = !bins.length || busy; $('save-draft').disabled = !bins.length || busy; $('start-emulation').disabled = !bins.length || busy;
  }
  window.syncScenarioFleet = value => {
    currentFleet = value;
    value.bins.forEach((bin, index) => {
      if (!settings.has(bin.id)) settings.set(bin.id, { id: bin.id, mode: index % 2 ? 'inventory' : 'collection',
        rateKgPerMinute: Number(((bin.capacityKg || 10) * [0.015, 0.012, 0.018, 0.02, 0.01][index % 5]).toFixed(3)),
        alertPercent: index % 2 ? 20 : (bin.alertThresholdPercent || 85), serviceMinutes: 2 });
    });
    renderSettings();
    if (!initialized && !busy) { message(value.bins.length ? 'Ready. Review the demo assumptions, then compare strategies. No live bins will change.' : 'Import the nine-bin ontology into Ditto, then refresh.'); initialized = true; }
  };
  function config() {
    remember();
    return { kind: 'operations', name: $('scenario-name').value, warehouseId: $('scenario-warehouse').value || null,
      horizonMinutes: $('scenario-horizon').valueAsNumber, delayMinutes: $('scenario-delay').valueAsNumber,
      travelMinutes: $('scenario-travel').valueAsNumber, localTravelMinutes: $('scenario-local').valueAsNumber,
      variabilityPercent: $('scenario-variation').valueAsNumber, runs: $('scenario-runs').valueAsNumber, seed: $('scenario-seed').valueAsNumber,
      burst: $('scenario-pattern').value === 'burst' ? { startMinute: $('burst-start').valueAsNumber, durationMinutes: $('burst-duration').valueAsNumber, multiplier: 2 } : null,
      bins: selectedBins().map(bin => ({ ...settings.get(bin.id) })) };
  }
  function fillDraft(draft) {
    if (!currentFleet) return message('Wait for Ditto to load before opening a draft.', true);
    remember();
    const value = draft.config;
    $('scenario-name').value = value.name; $('scenario-warehouse').value = value.warehouseId || '';
    if ($('scenario-warehouse').value !== (value.warehouseId || '')) return message('This draft’s warehouse is absent. Import its model before loading it.', true);
    if (value.kind === 'operations') {
      const map = { horizon: 'horizonMinutes', delay: 'delayMinutes', travel: 'travelMinutes', local: 'localTravelMinutes', variation: 'variabilityPercent', runs: 'runs', seed: 'seed' };
      for (const [id, key] of Object.entries(map)) $('scenario-' + id).value = value[key];
      $('scenario-pattern').value = value.burst ? 'burst' : 'steady';
      $('burst-start').value = value.burst?.startMinute ?? 20; $('burst-duration').value = value.burst?.durationMinutes ?? 10;
      for (const bin of value.bins) settings.set(bin.id, { ...bin });
      message('Loaded “' + value.name + '”. Compare to use a fresh Ditto snapshot.');
    } else {
      // Keep old drafts usable, but make the change of model explicit.
      $('scenario-horizon').value = Math.max(5, Math.min(240, value.horizonMinutes));
      for (const bin of selectedBins()) settings.set(bin.id, { id: bin.id, mode: value.rateKgPerMinute < 0 ? 'inventory' : 'collection',
        rateKgPerMinute: Math.abs(value.rateKgPerMinute), alertPercent: value.rateKgPerMinute < 0 ? 20 : (bin.alertThresholdPercent || 85), serviceMinutes: 2 });
      $('scenario-pattern').value = 'steady';
      message('Converted the old linear draft to team simulation assumptions. Review purposes and rates; its single emptying event is replaced by team service.');
    }
    // The form currently shows previous values: rebuild without remembering them again.
    $('bin-configs').replaceChildren(); formKey = ''; renderSettings(true); updatePattern(); stale();
  }
  async function loadDrafts() {
    try {
      const result = await api('/api/scenarios');
      $('saved-drafts').replaceChildren(...(result.scenarios.length ? result.scenarios.map(draft => {
        const button = el('button', '', 'draft-button'); button.type = 'button';
        button.append(el('p', draft.config.name, 'font-semibold text-sm'), el('p', number(draft.config.horizonMinutes) + ' min · ' + (draft.config.kind === 'operations' ? 'Team simulation' : 'Legacy linear draft'), 'text-sm muted mt-1'));
        button.onclick = () => { if (!busy) fillDraft(draft); }; return button;
      }) : [el('p', 'No drafts saved yet.', 'text-sm muted')]));
    } catch (error) { $('saved-drafts').replaceChildren(el('p', error.message, 'text-sm')); }
  }
  function svgNode(tag, attributes, text = '') {
    const node = document.createElementNS('http://www.w3.org/2000/svg', tag);
    for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
    node.textContent = text; return node;
  }
  function drawChart() {
    if (!lastResult || $('scenario-page').hidden) return;
    const series = lastResult.comparisons, maximum = Math.max(1, ...series.flatMap(p => p.baseline.samples.map(s => s.overflowKg + s.unmetKg)));
    const width = Math.max(180, $('forecast-chart').clientWidth), height = 280, left = 48, right = 14, top = 15, bottom = 45;
    const x = t => left + t / lastResult.scenario.horizonMinutes * (width - left - right), y = n => height - bottom - n / maximum * (height - top - bottom);
    const svg = svgNode('svg', { viewBox: '0 0 ' + width + ' ' + height, role: 'img', 'aria-label': 'Cumulative lost kilograms by strategy. Exact totals are in the comparison table.' });
    for (let i = 0; i <= 4; i++) {
      const n = maximum * i / 4, t = lastResult.scenario.horizonMinutes * i / 4;
      svg.append(svgNode('line', { x1: left, x2: width - right, y1: y(n), y2: y(n), stroke: 'var(--color-base-300)' }),
        svgNode('text', { x: left - 8, y: y(n) + 5, 'text-anchor': 'end', 'font-size': 14, fill: 'currentColor' }, new Intl.NumberFormat(undefined, { maximumFractionDigits: 1, notation: 'compact' }).format(n)),
        svgNode('text', { x: x(t), y: height - 20, 'text-anchor': 'middle', 'font-size': 14, fill: 'currentColor' }, number(t)));
    }
    svg.append(svgNode('text', { x: width / 2, y: height - 1, 'text-anchor': 'middle', 'font-size': 14, fill: 'currentColor' }, 'Minutes from snapshot'));
    const palette = { fixed: '#ff9f1c', threshold: 'var(--color-secondary)', deadline: 'var(--color-primary)' };
    const legend = series.map((item, index) => {
      svg.append(svgNode('path', { d: item.baseline.samples.map((s, i) => (i ? 'L' : 'M') + x(s.minute).toFixed(2) + ',' + y(s.overflowKg + s.unmetKg).toFixed(2)).join(' '), fill: 'none', stroke: palette[item.id], 'stroke-width': 2.5, 'stroke-dasharray': index === 0 ? '6 3' : index === 1 ? '2 3' : 'none' }));
      const span = el('span'), swatch = el('span', '', 'chart-key'); swatch.style.background = palette[item.id];
      span.append(swatch, document.createTextNode(item.name)); return span;
    });
    $('forecast-chart').replaceChildren(svg); $('chart-legend').replaceChildren(...legend);
  }
  function tableRow(values) { const row = el('tr'); values.forEach((value, i) => row.append(el(i ? 'td' : 'th', value))); return row; }
  function renderSchedule() {
    if (!lastResult) return;
    const run = lastResult.comparisons.find(p => p.id === $('result-policy').value).baseline;
    const list = el('ol');
    for (const job of run.jobs) {
      const item = el('li'), action = job.mode === 'collection' ? 'Empty' : 'Replenish';
      item.append(el('strong', number(job.departAt) + '–' + number(Math.min(job.completeAt, lastResult.scenario.horizonMinutes)) + ' min · ' + action + ' ' + job.binId),
        el('p', warehouseName(job.warehouseId) + ' · ' + number(job.travelMinutes) + ' min travel + ' + number(job.serviceMinutes) + ' min service · ' + (job.completed ? 'Completed at ' + number(job.completeAt) + ' min' : 'Still in progress at scenario end'), 'text-sm muted mt-1'));
      list.append(item);
    }
    $('team-schedule').replaceChildren(run.jobs.length ? list : el('p', 'No service was dispatched within this duration.', 'text-sm muted'));
    $('forecast-rows').replaceChildren(...run.bins.map(bin => {
      const initial = lastResult.model.find(b => b.id === bin.id);
      return tableRow([bin.id + ' · ' + bin.mode, number(initial.initialWeightKg) + ' → ' + number(bin.weightKg) + ' kg', bin.firstLossAt === null ? 'None in this run' : number(bin.firstLossAt) + ' min', number(bin.overflowKg + bin.unmetKg), String(bin.services)]);
    }));
  }
  function renderResult(result) {
    lastResult = result; $('preview-empty').hidden = true; $('preview-output').hidden = false; $('result-stale').hidden = true;
    $('preview-context').textContent = result.model.length + ' bins · ' + number(result.scenario.horizonMinutes) + ' minutes · Ditto snapshot ' + new Date(result.startingReadAt).toLocaleString();
    const job = result.recommendation;
    if (job) {
      $('next-decision').replaceChildren(el('p', (job.mode === 'collection' ? 'Empty ' : 'Replenish ') + job.binId + ' in ' + warehouseName(job.warehouseId), 'decision-title'),
        el('p', 'Dispatch at ' + number(job.departAt) + ' min · arrive ' + number(job.arriveAt) + ' min · finish ' + number(job.completeAt) + ' min.', 'text-sm mt-2'),
        el('p', 'At dispatch: ' + number(job.percent) + '% of capacity, ' + number(job.rateKgPerMinute) + ' kg/min ' + (job.mode === 'collection' ? 'arriving' : 'being consumed') + '. ' + (job.deadlineIn === null ? 'No current demand deadline.' : 'Full/empty in ' + number(job.deadlineIn) + ' min at that rate; travel + service needs ' + number(job.completionIn) + ' min. Safety margin: ' + number(job.slackMinutes) + ' min. Negative means the team cannot finish before loss begins.'), 'text-sm muted mt-3'));
    } else $('next-decision').replaceChildren(el('p', 'No service is due within this scenario. Increase demand or duration to test the queue.', 'mt-3'));
    if (job) {
      const margins = result.ranking.filter(bin => bin.useful && bin.slackMinutes !== null).slice(0, 3);
      $('next-decision').append(el('p', 'The rule selects the smallest safety margin among eligible bins. Snapshot margins: ' + margins.map(bin => bin.binId + ' ' + number(bin.slackMinutes) + ' min').join('; ') + '.', 'text-sm mt-3'));
      if (!job.completed) $('next-decision').append(el('p', 'This job finishes after the scenario ends; no completed service is counted for it.', 'text-sm mt-2'));
    }
    const base = result.comparisons.find(p => p.id === 'deadline').baseline, delayed = result.delayed;
    const delta = result.delayImpact.lossKg;
    $('delay-result').replaceChildren(el('p', 'Start the same rule ' + number(result.scenario.delayMinutes) + ' minutes later: ' + number(delayed.lossKg) + ' kg lost, compared with ' + number(base.lossKg) + ' kg starting immediately.', 'mt-3'),
      el('p', (Math.abs(delta) < 0.005 ? 'No material change in total lost kg.' : number(Math.abs(delta)) + ' kg ' + (delta > 0 ? 'more' : 'less') + ' lost in the delayed run.') + ' Collection overflow: ' + number(delayed.overflowKg) + ' kg; unmet inventory demand: ' + number(delayed.unmetKg) + ' kg. This re-runs the whole queue with identical nominal demand.', 'text-sm muted mt-2'));
    $('comparison-rows').replaceChildren(...result.comparisons.map(p => tableRow([p.name, number(p.baseline.overflowKg) + ' kg', number(p.baseline.unmetKg) + ' kg', String(p.baseline.binsWithLoss), String(p.baseline.completedServices), number(p.baseline.busyPercent) + '%'])));
    const best = Math.min(...result.comparisons.map(p => p.baseline.lossKg));
    $('comparison-insight').textContent = 'Lowest total lost kg in this nominal run: ' + result.comparisons.filter(p => Math.abs(p.baseline.lossKg - best) < 0.005).map(p => p.name).join(' / ') + '. No strategy is guaranteed to win every workload.';
    $('trial-context').textContent = result.scenario.runs + ' synthetic trials, seed ' + result.scenario.seed + ', demand varies ±' + number(result.scenario.variabilityPercent) + '% each minute. Same workload per strategy per trial. Counts are demo outcomes, not real-world failure probabilities.';
    $('trial-rows').replaceChildren(...result.comparisons.map(p => tableRow([p.name, p.trials.withLoss + ' / ' + p.trials.count, number(p.trials.meanLossKg) + ' kg', number(p.trials.p90LossKg) + ' kg'])));
    const assumptions = [...result.assumptions];
    if (result.initialExcessKg > 0) assumptions.unshift('The snapshot already exceeds rated capacity by ' + number(result.initialExcessKg) + ' kg. That pre-existing excess is removed before this run; it is not counted as new overflow.');
    $('preview-assumptions').replaceChildren(...assumptions.map(text => el('li', text)));
    if (result.initialExcessKg > 0) $('preview-context').textContent += ' · ' + number(result.initialExcessKg) + ' kg pre-existing excess removed (see assumptions)';
    renderSchedule(); drawChart(); $('view-results').hidden = false;
  }
  async function action(save) {
    if (busy || !$('scenario-form').reportValidity()) return;
    busy = true; const input = config();
    const controls = [...$('scenario-form').querySelectorAll('input, select, button'), $('emulation-count'), $('start-emulation')]; controls.forEach(c => c.disabled = true);
    $('preview').textContent = save ? 'Compare strategies' : 'Comparing…';
    message(save ? 'Saving local assumptions…' : 'Comparing three strategies and synthetic trials from a Ditto snapshot…');
    try {
      const result = await api(save ? '/api/scenarios' : '/api/simulation/preview', input);
      if (save) { message('Draft saved locally.'); await loadDrafts(); }
      else {
        renderResult(result); message('Comparison ready. No MQTT sent; live Ditto Things unchanged.');
        if (launchingFromStart) {
          await showActivationProgress(input.runs);
          launchingFromStart = false;
          $('launch-feedback').textContent = 'Emulations ready. Opening the warehouse dashboard…';
          location.hash = '#overview';
        } else showResults();
      }
    } catch (error) {
      message(error.message, true);
      if (launchingFromStart) {
        $('launch-feedback').textContent = 'Simulation could not start: ' + error.message;
        $('activation-status').textContent = 'Processing failed. Check the backend connection and try again.';
        $('start-emulation').textContent = 'Activate Parallel Processing';
        launchingFromStart = false;
      }
      if (/burst/i.test(error.message)) $('scenario-pattern').closest('details').open = true;
      if (/bin-/.test(error.message)) $('bin-configs').closest('details').open = true;
    }
    finally { busy = false; controls.forEach(c => c.disabled = false); $('start-emulation').disabled = $('preview').disabled; if (!launchingFromStart) $('start-emulation').textContent = 'Activate Parallel Processing'; $('preview').textContent = 'Compare strategies'; updatePattern(); }
  }
  async function showActivationProgress(count) {
    const log = $('activation-log');
    const delay = Math.max(25, Math.min(90, 1800 / count));
    for (let index = 1; index <= count; index++) {
      const line = el('p', 'Emulation ' + index + ' / ' + count + ' · simulation complete', 'activation-log-line');
      log.append(line);
      $('activation-progress-fill').style.width = Math.round(index / count * 100) + '%';
      $('activation-status').textContent = 'Completed ' + index + ' of ' + count + ' emulation runs.';
      await new Promise(resolve => setTimeout(resolve, delay));
    }
  }
  function updatePattern() { $('burst-start').disabled = $('burst-duration').disabled = $('scenario-pattern').value === 'steady'; }
  function showResults() { $('forecast-title').scrollIntoView({ block: 'start' }); $('forecast-title').focus({ preventScroll: true }); }
  $('scenario-form').addEventListener('input', stale);
  $('scenario-form').addEventListener('invalid', event => { let parent = event.target.parentElement; while (parent) { if (parent.tagName === 'DETAILS') parent.open = true; parent = parent.parentElement; } }, true);
  $('scenario-warehouse').onchange = () => { renderSettings(); stale(); };
  $('scenario-pattern').onchange = updatePattern;
  $('scenario-form').onsubmit = event => { event.preventDefault(); void action(false); };
  $('save-draft').onclick = () => action(true);
  $('result-policy').onchange = renderSchedule;
  $('view-results').onclick = showResults;
  function syncEmulationPresets() {
    const selected = $('emulation-count').value;
    for (const button of $('emulation-presets').querySelectorAll('[data-emulation-count]')) {
      button.setAttribute('aria-pressed', String(button.dataset.emulationCount === selected));
    }
  }
  $('scenario-runs').addEventListener('input', () => { $('emulation-count').value = $('scenario-runs').value; syncEmulationPresets(); });
  $('emulation-count').addEventListener('input', () => { $('scenario-runs').value = $('emulation-count').value; syncEmulationPresets(); });
  $('emulation-presets').addEventListener('click', event => {
    const button = event.target.closest('[data-emulation-count]');
    if (!button) return;
    $('emulation-count').value = button.dataset.emulationCount;
    $('scenario-runs').value = button.dataset.emulationCount;
    syncEmulationPresets();
  });
  $('start-emulation').onclick = () => {
    const count = $('emulation-count');
    if (!count.reportValidity()) return;
    if (!$('scenario-form').reportValidity()) return;
    $('scenario-runs').value = count.value;
    $('launch-feedback').textContent = 'Running ' + count.value + ' simulation runs…';
    $('activation-console').hidden = false;
    $('activation-status').textContent = 'Running ' + count.value + ' emulation runs against the current warehouse snapshot…';
    $('activation-log').replaceChildren();
    $('activation-progress-fill').style.width = '0%';
    $('start-emulation').textContent = 'HPC Processing…';
    launchingFromStart = true;
    $('preview').click();
  };
  window.addEventListener('resize', drawChart);
  window.initializeScenarios = () => { void loadDrafts(); drawChart(); };
  $('preview').disabled = $('save-draft').disabled = true;
  if (fleet) window.syncScenarioFleet(fleet);
  if (location.hash === '#scenarios') window.initializeScenarios();
})();

/* ===== ui-look (appended) — presentation only, no logic changes ===== */
(() => {
  const style = document.createElement('style'); style.textContent = `/* --- Live panel motion --- */
.overview-hero { animation:heroBorder 6s ease-in-out infinite alternate; }
@keyframes heroBorder { to { border-color:#2a95e8; box-shadow:0 18px 50px #0008,0 0 36px #087cff40,inset 0 1px #92caff33; } }
.hero-summary,.warehouse-section,.filters { backdrop-filter:blur(6px); }
.summary-fill,.detail-meter span,.capacity-meter .fill { position:relative; overflow:hidden; }
.summary-fill::after,.detail-meter span::after,.capacity-meter .fill::after { content:""; position:absolute; inset:0;
  background:linear-gradient(90deg,transparent,#ffffff80,transparent); transform:translateX(-100%); animation:shimmer 2.8s ease-in-out infinite; }
@keyframes shimmer { to { transform:translateX(100%); } }
.mqtt-dot { animation:livePulse 1.6s ease-in-out infinite; }
@keyframes livePulse { 50% { transform:scale(1.6); opacity:.45; } }

/* --- Bin art (rendered by your JS) --- */
.bin-art { animation:binFloat 4s ease-in-out infinite; }
.warehouse-focus-art { position:relative; perspective:700px; }
.warehouse-focus-art::after { content:""; position:absolute; bottom:8px; width:62%; height:18px; border-radius:50%;
  border:2px solid #08dca088; box-shadow:0 0 22px #08dca0aa; animation:ringPulse 2.4s ease-out infinite; }
@keyframes binFloat { 50% { transform:translateY(-8px) rotateY(8deg); } }
@keyframes ringPulse { from { transform:scale(.7); opacity:1; } to { transform:scale(1.25); opacity:0; } }
.bin-mini { transition:transform .25s, border-color .25s, background .25s; }
.bin-mini:hover { transform:translateY(-5px) scale(1.04); }
.bin-art-mini { transition:transform .35s; }
.bin-mini:hover .bin-art-mini { transform:rotateY(18deg) scale(1.06); }
.warehouse-section,.bin-record { transition:transform .25s, box-shadow .25s; }
.warehouse-section:hover { box-shadow:0 14px 40px #0006,0 0 26px #087cff30,inset 0 1px #b7d9ff1c; }


/* hero layout: title top-left, scene lower-right, summary overlays like the mockup */
.overview-hero{min-height:470px}
.hero-copy{align-self:start;padding-top:.25rem}
.hero-summary{align-self:start}
.warehouse-scene{left:26%;right:3%;top:auto;bottom:0;height:auto;aspect-ratio:1507/634;opacity:1;
 -webkit-mask-image:linear-gradient(90deg,transparent 0,#000 9%,#000 93%,transparent 100%);mask-image:linear-gradient(90deg,transparent 0,#000 9%,#000 93%,transparent 100%)}
.warehouse-scene img{display:block;width:100%;height:100%;object-fit:contain;filter:none;
 -webkit-mask-image:linear-gradient(180deg,transparent 0,#000 18%,#000 94%,transparent 100%);mask-image:linear-gradient(180deg,transparent 0,#000 18%,#000 94%,transparent 100%)}
.warehouse-focus:has(.detail-status[data-state=attention]) .warehouse-focus-art::after{border-color:#ffb51d88;box-shadow:0 0 22px #ffb51daa}
.warehouse-focus:has(.detail-status[data-state=over-capacity]) .warehouse-focus-art::after{border-color:#ff365788;box-shadow:0 0 22px #ff3657aa}
.bin-art{max-width:230px;height:250px}
.bin-art-mini{max-width:120px;height:120px}
/* 3D rotating logo */
.logo3d{display:grid;place-items:center;width:46px;height:48px;perspective:240px;filter:drop-shadow(0 0 10px #1a8cff)}
.logo3d .cube{position:relative;width:26px;height:26px;transform-style:preserve-3d;animation:logoSpin 9s linear infinite}
.logo3d .cube i{position:absolute;inset:0;border:1.5px solid #8fdcff;background:linear-gradient(145deg,#3a96ff66,#0a2a5ad9);box-shadow:inset 0 0 9px #56c8ffaa}
.logo3d .cube i:nth-child(1){transform:translateZ(13px)}
.logo3d .cube i:nth-child(2){transform:rotateY(90deg) translateZ(13px)}
.logo3d .cube i:nth-child(3){transform:rotateY(180deg) translateZ(13px)}
.logo3d .cube i:nth-child(4){transform:rotateY(-90deg) translateZ(13px)}
.logo3d .cube i:nth-child(5){transform:rotateX(90deg) translateZ(13px);background:linear-gradient(#bfeaff,#3f8de0)}
.logo3d .cube i:nth-child(6){transform:rotateX(-90deg) translateZ(13px);background:#0a2a5a}
.logo3d .cube b{position:absolute;left:8px;top:8px;width:10px;height:10px;border-radius:2px;background:#10e89a;box-shadow:0 0 14px #10e89a,0 0 4px #fff;animation:corePulse 2s ease-in-out infinite}
@keyframes logoSpin{from{transform:rotateX(-24deg) rotateY(0)}to{transform:rotateX(-24deg) rotateY(360deg)}}
@keyframes corePulse{50%{opacity:.45;transform:scale(.75)}}
@media (max-width:800px){.overview-hero{min-height:0}.warehouse-scene{position:relative;left:0;right:0;width:100%;order:3;opacity:.9;margin-top:.5rem}.hero-summary{align-self:stretch}}
@media (prefers-reduced-motion:reduce){.logo3d .cube,.logo3d .cube b{animation:none!important}}
@media (prefers-reduced-motion:reduce) { .iso-world,.iso-scan,.iso-fork,.wh-tag,.wh .front i,.overview-hero,.mqtt-dot,.bin-art,
  .warehouse-focus-art::after,.summary-fill::after,.detail-meter span::after,.capacity-meter .fill::after { animation:none !important; } }
`; document.head.append(style);
  const icon = document.querySelector('.brand svg');
  if (icon) { const logo = document.createElement('span'); logo.className = 'logo3d'; logo.setAttribute('aria-hidden', 'true');
    logo.innerHTML = '<span class="cube"><i></i><i></i><i></i><i></i><i></i><i></i><b></b></span>'; icon.replaceWith(logo); }
  let artId = 0;
  window.makeBinArt = function (bin, mini) {
    const svg = svgEl('svg', { viewBox: '0 0 200 244', class: mini ? 'bin-art bin-art-mini' : 'bin-art', 'aria-hidden': 'true' });
    svg.style.animationDelay = -(performance.now() % 4000) + 'ms';
    const colors = { normal: '#06e2a0', attention: '#ffb72d', 'over-capacity': '#ff3e5d', 'awaiting-reading': '#4caeff', unconfigured: '#4caeff' };
    const color = colors[bin.status] || '#4caeff', id = 'a' + (++artId);
    const ratio = bin.hasReading ? Math.min(1, Math.max(0, bin.weightKg / bin.capacityKg)) : 0;
    const fh = ratio * 88, pts = p => p.map(q => q.join(',')).join(' ');
    const poly = (p, a) => svgEl('polygon', { points: pts(p), ...a });
    const L = [[30, 70], [100, 105], [100, 205], [30, 170]], R = [[100, 105], [170, 70], [170, 170], [100, 205]];
    const lf = [[30, 170 - fh], [100, 205 - fh], [100, 205], [30, 170]], rf = [[100, 205 - fh], [170, 170 - fh], [170, 170], [100, 205]];
    const defs = svgEl('defs');
    const pg = svgEl('radialGradient', { id: id + 'p', cx: .35, cy: .3, r: .8 });
    pg.append(svgEl('stop', { offset: 0, 'stop-color': '#fff', 'stop-opacity': .95 }), svgEl('stop', { offset: .4, 'stop-color': color }), svgEl('stop', { offset: 1, 'stop-color': color, 'stop-opacity': .75 }));
    const gg = svgEl('linearGradient', { id: id + 'g', x1: 0, y1: 0, x2: 1, y2: 1 });
    gg.append(svgEl('stop', { offset: 0, 'stop-color': '#e2f6ff', 'stop-opacity': .32 }), svgEl('stop', { offset: .5, 'stop-color': '#6cc0ff', 'stop-opacity': .04 }), svgEl('stop', { offset: 1, 'stop-color': '#e2f6ff', 'stop-opacity': .16 }));
    const cl = svgEl('clipPath', { id: id + 'l' }); cl.append(poly(lf, {}));
    const cr = svgEl('clipPath', { id: id + 'r' }); cr.append(poly(rf, {}));
    defs.append(pg, gg, cl, cr); svg.append(defs);
    // ground glow + ring, base slab
    svg.append(svgEl('ellipse', { cx: 100, cy: 216, rx: 92, ry: 20, fill: color, opacity: .18, filter: 'blur(8px)' }),
      svgEl('ellipse', { cx: 100, cy: 216, rx: 92, ry: 20, fill: 'none', stroke: color, 'stroke-width': 2.5, opacity: .85 }),
      poly([[100, 134], [176, 172], [100, 210], [24, 172]], { fill: '#16314f', stroke: '#7fd0ff', 'stroke-width': 1.5 }),
      poly([[24, 172], [100, 210], [100, 221], [24, 183]], { fill: '#24476b', stroke: '#7fd0ff', 'stroke-width': 1.5 }),
      poly([[100, 210], [176, 172], [176, 183], [100, 221]], { fill: '#1a3a5c', stroke: '#7fd0ff', 'stroke-width': 1.5 }));
    // glass interior
    svg.append(poly(L, { fill: '#0b2540', opacity: .6 }), poly(R, { fill: '#0e2e4a', opacity: .5 }));
    if (fh > 1) {
      svg.append(poly([[100, 135 - fh], [170, 170 - fh], [100, 205 - fh], [30, 170 - fh]], { fill: color, opacity: .5 }),
        poly(lf, { fill: color, opacity: .5 }), poly(rf, { fill: color, opacity: .38 }));
      const du = mini ? .16 : .105, dv = mini ? 14 : 10, r = mini ? 5.4 : 4.6;
      const gl = svgEl('g', { 'clip-path': 'url(#' + id + 'l)' }), gr = svgEl('g', { 'clip-path': 'url(#' + id + 'r)' });
      for (let j = 0, v = 5; v < fh + 5; v += dv * .9, j++)
        for (let i = 0, u = .07 + (j % 2) * du / 2; u < .98; u += du, i++) {
          const jx = Math.sin(i * 12.9 + j * 7.1) * 1.2, jy = Math.cos(i * 5.3 + j * 3.7) * 1.2;
          gl.append(svgEl('circle', { cx: (30 + 70 * u + jx).toFixed(1), cy: (170 + 35 * u - v + jy).toFixed(1), r, fill: 'url(#' + id + 'p)' }));
          gr.append(svgEl('circle', { cx: (100 + 70 * u + jx).toFixed(1), cy: (205 - 35 * u - v + jy).toFixed(1), r, fill: 'url(#' + id + 'p)', opacity: .88 }));
        }
      svg.append(gl, gr);
    }
    // glass sheen + edges
    svg.append(poly(L, { fill: 'url(#' + id + 'g)' }), poly(R, { fill: 'url(#' + id + 'g)' }),
      poly([[36, 78], [48, 84], [48, 176], [36, 170]], { fill: '#fff', opacity: .14 }),
      svgEl('path', { d: 'M30 70v100M100 105v100M170 70v100M100 35v100', stroke: '#9fdcff', 'stroke-width': 2, 'stroke-opacity': .75, fill: 'none' }));
    // lid with status light
    svg.append(poly([[24, 58], [100, 96], [100, 108], [24, 70]], { fill: '#2a4d73', stroke: '#cfeeff', 'stroke-width': 1.5 }),
      poly([[100, 96], [176, 58], [176, 70], [100, 108]], { fill: '#1c3a5c', stroke: '#cfeeff', 'stroke-width': 1.5 }),
      poly([[100, 20], [176, 58], [100, 96], [24, 58]], { fill: '#4b79a8', stroke: '#e2f6ff', 'stroke-width': 2 }),
      poly([[100, 32], [158, 58], [100, 84], [42, 58]], { fill: '#0d2239', stroke: '#65bcfa', 'stroke-width': 1.5 }),
      poly([[100, 50], [122, 59], [100, 69], [78, 59]], { fill: color, opacity: .95 }));
    return svg;
  };

  if (typeof fleet !== 'undefined' && fleet && typeof renderOverview === 'function') renderOverview();
})();
