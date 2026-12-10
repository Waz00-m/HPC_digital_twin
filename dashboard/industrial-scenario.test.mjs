import assert from 'node:assert/strict';
import { test } from 'node:test';
import { previewIndustrialScenario } from './industrial-scenario.mjs';
import { demoConfiguration, projectBins } from './public/warehouse-seed.mjs';
import { createDashboard } from './server.mjs';

const scenario = {
  warehouseNumber: 1, purpose: 'collection', horizonMinutes: 60, rateKgPerMinute: 0, delayMinutes: 10,
};
function snapshot(reading = (bin, index) => index !== 18 ? bin.capacityKg * 0.4 : null) {
  return {
    readAt: '2026-12-09T09:30:00Z',
    bins: demoConfiguration().bins.map((bin, index) => {
      const weightKg = reading(bin, index);
      return { id: bin.binId, warehouseId: bin.warehouseId, capacityKg: bin.capacityKg,
        alertThresholdPercent: bin.alertThresholdPercent, hasReading: weightKg !== null, weightKg };
    }),
  };
}

test('an industrial scenario preserves all 150 positions and derives copied starting readings', () => {
  const fleet = snapshot();
  const before = structuredClone(fleet);
  const result = previewIndustrialScenario(fleet, { ...scenario, warehouseNumber: 69 });
  const projected = projectBins(fleet.bins, 69);

  assert.equal(result.eligibleBins, 149);
  assert.equal(result.totalBins, 150);
  assert.equal(result.startingReadAt, fleet.readAt);
  assert.equal(result.bins.length, 150);
  assert.deepEqual(result.bins, result.delayedBins);
  assert.equal(result.firstIntervention, null);
  for (const [index, bin] of result.bins.entries()) {
    const expected = projected[index];
    assert.equal(bin.id, expected.id);
    assert.equal(bin.initialWeightKg, expected.weightKg);
    assert.equal(bin.weightKg, expected.weightKg);
    assert.equal(bin.status, expected.hasReading ? 'normal' : 'awaiting-reading');
  }
  assert.deepEqual(fleet, before);
});

test('inventory compares one immediate and one delayed team from the same snapshot', () => {
  const fleet = snapshot((_bin, index) => index === 149 ? 0 : null);
  const result = previewIndustrialScenario(fleet, { ...scenario, purpose: 'inventory', rateKgPerMinute: 2, delayMinutes: 5 });

  assert.equal(result.eligibleBins, 1);
  assert.deepEqual(result.firstIntervention, { binId: 'bin-150', minute: 0, completeMinute: 2.5, action: 'replenish' });
  assert.deepEqual(result.baseline, { lossKg: 5, completedJobs: 1, binsWithLoss: 1, atRiskBins: 0 });
  assert.deepEqual(result.delayed, { lossKg: 15, completedJobs: 1, binsWithLoss: 1, atRiskBins: 0 });
  assert.equal(result.bins.at(-1).weightKg, 2585);
  assert.equal(result.delayedBins.at(-1).weightKg, 2595);
});

test('industrial scenario rejects malformed settings and a missing source fleet', () => {
  const fleet = snapshot();
  assert.throws(() => previewIndustrialScenario(fleet, { ...scenario, warehouseNumber: 151 }), /Warehouse 1 to 150/);
  assert.throws(() => previewIndustrialScenario(fleet, { ...scenario, horizonMinutes: '60' }), /Duration/);
  assert.throws(() => previewIndustrialScenario(fleet, { ...scenario, delayMinutes: null }), /Delay/);
  assert.throws(() => previewIndustrialScenario(fleet, { ...scenario, delayMinutes: 90 }), /Delay/);
  assert.throws(() => previewIndustrialScenario(fleet, { ...scenario, rateKgPerMinute: -1 }), /Demand/);
  assert.throws(() => previewIndustrialScenario({ ...fleet, bins: fleet.bins.slice(1) }, scenario), /configured Warehouse 1/);
  assert.throws(() => previewIndustrialScenario(snapshot(() => null), scenario), /at least one bin/);
});

test('dashboard serves a read-only industrial scenario scoped to a copied warehouse', async () => {
  const fleet = snapshot();
  const before = structuredClone(fleet);
  const app = await createDashboard({ port: 0, fleetProvider: async () => fleet });
  const url = app.url + '/api/industrial/scenario';
  const query = { method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ ...scenario, warehouseNumber: 36 }) };

  try {
    const response = await fetch(url, query);
    assert.equal(response.status, 200);
    const result = await response.json();
    assert.equal(result.previewOnly, true);
    assert.equal(result.warehouseNumber, 36);
    assert.equal(result.bins.length, 150);
    const badOrigin = await fetch(url, { ...query, headers: { ...query.headers, origin: 'https://example.org' } });
    assert.equal(badOrigin.status, 403);
    assert.deepEqual(fleet, before);
  } finally {
    await app.close();
  }
});
