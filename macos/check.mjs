import { writeFile } from 'node:fs/promises';
import { createDittoClient } from '../shared/ditto-client.mjs';
import { normalizeFleet } from '../shared/fleet.mjs';
import { publishAluminiumDemo } from '../simulator/publish-aluminium-demo.mjs';
import { assertHistoryReady } from './history-readiness.mjs';

const client = createDittoClient();
const connectionId = client.namespace === 'smartbin' ? 'smartbin-native-mqtt' : client.namespace + '-native-mqtt';
const seedMissing = process.argv.includes('--seed-missing');
const report = process.argv.includes('--report');
async function retry(action, description, seconds = 120) {
  const deadline = Date.now() + seconds * 1000;
  let last;
  while (Date.now() < deadline) {
    try { return await action(); } catch (error) { last = error; await new Promise(resolve => setTimeout(resolve, 1500)); }
  }
  throw new Error(description + ': ' + last?.message);
}
async function api(origin, path, body) {
  const response = await fetch(origin + path, { signal: AbortSignal.timeout(20000), ...(body ? { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) } : {}) });
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || ('HTTP ' + response.status));
  return value;
}
async function waitNative() {
  await retry(async () => {
    const status = await client.request('/connections/' + encodeURIComponent(connectionId) + '/status', { admin: true });
    if (status.liveStatus !== 'open' || !status.clientStatus?.some(item => item.status === 'open') ||
        !status.sourceStatus?.length || !status.sourceStatus.every(item => item.status === 'open')) throw new Error('Waiting for Ditto native MQTT to subscribe.');
  }, 'Native MQTT readiness');
}
async function model() {
  const things = await client.readThings({ refresh: true });
  const bins = things.filter(t => t.attributes?.type === 'SmartBin' && t.attributes?.isDemo === true);
  const areas = things.filter(t => t.attributes?.type === 'Warehouse' && t.attributes?.isDemo === true);
  if (bins.length !== 9 || areas.length !== 7) throw new Error('Expected nine illustrative aluminium bins in seven plant areas. Run Install-Mac.command to import the aluminium demo ontology.');
  return { things, bins, areas };
}

if (process.argv.includes('--check-provisioned')) {
  await model();
  await waitNative();
  console.log('Existing nine-bin aluminium demo model and native MQTT connection are ready.');
  process.exit(0);
}
if (process.argv.includes('--configure')) {
  await retry(model, 'Aluminium ontology indexing');
  await import('../mqtt/configure-ditto.mjs');
  await waitNative();
  process.exit(0);
}

const dashboard = 'http://127.0.0.1:4321', history = 'http://127.0.0.1:4322';
if (process.argv.includes('--status')) {
  const values = await Promise.allSettled([api(dashboard, '/api/fleet'), api(history, '/api/metrics')]);
  console.log(JSON.stringify({ dashboard: values[0].status === 'fulfilled'
    ? { bins: values[0].value.bins.length, plantAreas: values[0].value.warehouses.length }
    : { error: values[0].reason.message },
    history: values[1].status === 'fulfilled' ? values[1].value : { error: values[1].reason.message } }, null, 2));
  process.exit(values.every(value => value.status === 'fulfilled') ? 0 : 1);
}

await retry(async () => { await api(dashboard, '/api/fleet'); await api(history, '/health'); }, 'Dashboard/history startup');
const fleet = normalizeFleet((await model()).things);
await waitNative();
if (seedMissing) {
  const published = await publishAluminiumDemo({ onlyMissing: true });
  console.log('Aluminium demo MQTT seed: ' + JSON.stringify(published));
}
const stored = await retry(async () => {
  const health = await api(history, '/health');
  assertHistoryReady(health);
  const latest = await api(history, '/api/latest');
  const valid = latest.rows.filter(row => row.model_type === 'SmartBin' && row.quality === 'valid');
  const demo = fleet.bins.filter(bin => valid.some(row => row.thing_id === bin.thingId));
  if (demo.length !== 9) throw new Error('Waiting for nine valid aluminium demo readings in Thing history. Rerun Install-Mac.command to seed missing readings.');
  return latest;
}, 'Aluminium Thing-history readiness', 180);
let run;
if (report) run = await api(history, '/api/model-runs', { model: 'pipeline-check' });
const result = { checkedAt: new Date().toISOString(), thingsStored: stored.count, bins: 9, plantAreas: 7,
  mqtt: 'native Ditto connectivity; values marked simulated', history: 'stored post-Ditto Things',
  modelRunId: run?.run_id ?? null, bossModelConnected: false, prediction: false,
  dashboard: 'http://127.0.0.1:4321/', historyApi: 'http://127.0.0.1:4322/api/metrics' };
if (report) await writeFile('/artifacts/setup-report.json', JSON.stringify(result, null, 2) + '\n');
console.log(JSON.stringify(result, null, 2));
