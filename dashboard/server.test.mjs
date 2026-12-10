import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, resolve, sep } from 'node:path';
import { createDashboard } from './server.mjs';
test('dashboard reads Python fleet snapshots and previews remain read-only', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'smartbin-dashboard-'));
  const fleet = { readAt: new Date().toISOString(), warehouses: [{ id: 'warehouse-b', name: 'Warehouse B' }],
    bins: [{ id: 'bin-002', thingId: 'smartbin:bin-002', warehouseId: 'warehouse-b', capacityKg: 50, alertThresholdPercent: 85,
      weightKg: 20, weightPercent: 40, hasReading: true, status: 'normal' }] };
  const app = await createDashboard({ port: 0, fleetProvider: async () => fleet, storePath: join(dir, 'scenarios.json') });
  const scenario = { name: 'Preview', rateKgPerMinute: 2, horizonMinutes: 30, stepMinutes: 1 };
  try {
    const snapshot = await (await fetch(app.url + '/api/fleet')).json();
    assert.equal(snapshot.bins[0].weightPercent, 40);
    const response = await fetch(app.url + '/api/simulation/preview', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(scenario) });
    assert.equal(response.status, 200); assert.equal((await response.json()).bins[0].thresholdAtMinute, 11.25);
    assert.deepEqual(fleet.bins[0].weightKg, 20);
    const operation = { kind: 'operations', name: 'One team', horizonMinutes: 30, runs: 3,
      bins: [{ id: 'bin-002', mode: 'inventory', rateKgPerMinute: 2, alertPercent: 20, serviceMinutes: 2 }] };
    const compared = await fetch(app.url + '/api/simulation/preview', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(operation) });
    assert.equal(compared.status, 200); assert.equal((await compared.json()).comparisons.length, 3);
    assert.deepEqual(fleet.bins[0].weightKg, 20);
    const forbidden = await fetch(app.url + '/api/scenarios', { method: 'POST', headers: { origin: 'https://example.com', 'content-type': 'application/json' }, body: JSON.stringify(scenario) });
    assert.equal(forbidden.status, 403);
    const saved = await fetch(app.url + '/api/scenarios', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(scenario) });
    assert.equal(saved.status, 201); assert.equal((await (await fetch(app.url + '/api/scenarios')).json()).scenarios.length, 1);
  } finally { await app.close(); assert.ok(resolve(dir).startsWith(resolve(tmpdir()) + sep + 'smartbin-dashboard-')); await rm(dir, { recursive: true, force: true }); }
});

test('the industrial home opens a validated warehouse count and preserves the legacy dashboard', async () => {
  const industrial = await createDashboard({ port: 0, industrialHome: true });
  const legacy = await createDashboard({ port: 0 });
  try {
    const [home, changeSize, invalid, oldHome] = await Promise.all([
      fetch(industrial.url + '/').then(response => response.text()),
      fetch(industrial.url + '/industrial-start?warehouses=12').then(response => response.text()),
      fetch(industrial.url + '/industrial-start?warehouses=151').then(response => response.text()),
      fetch(legacy.url + '/').then(response => response.text()),
    ]);
    assert.match(home, /How many warehouses/);
    assert.match(home, /action="\/warehouse-3d" method="get"/);
    assert.match(changeSize, /name="warehouses"[^>]+value="12"/);
    assert.match(invalid, /name="warehouses"[^>]+value="150"/);
    assert.match(oldHome, /No Emulations Yet/);
    assert.equal((await fetch(industrial.url + '/india-geometry.mjs')).status, 200);
  } finally { await Promise.all([industrial.close(), legacy.close()]); }
});
