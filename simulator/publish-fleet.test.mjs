import test from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, writeFile, rm, realpath } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, relative, isAbsolute } from 'node:path';
import { createApplication } from './server.mjs';
import { publishFleet } from './publish-fleet.mjs';
import mqtt from 'mqtt';

test('fleet publisher plans without a broker and bounds acknowledged MQTT load', async () => {
  const directory = await mkdtemp(join(tmpdir(), 'smartbin-publisher-'));
  const fleet = join(directory, 'fleet.jsonl');
  const entries = Array.from({ length: 3 }, (_, i) => {
    const binId = 'wh-001-bin-' + i;
    return { thingId: 'smartbin-scale:' + binId, attributes: { type: 'SmartBin', isSynthetic: true,
      binId, warehouseId: 'wh-001', capacityKg: 50, mqttTopic: 'smartbin/wh-001/' + binId + '/weight' } };
  });
  const app = await createApplication({ port: 0, mqttPort: 0 });
  let receiver;
  try {
    await writeFile(fleet, entries.map(value => JSON.stringify(value)).join('\n'));
    const plan = await publishFleet({ fleet, broker: 'mqtt://127.0.0.1:1' });
    assert.equal(plan.dry_run, true); assert.equal(plan.planned_messages, 3);
    const received = [];
    receiver = await mqtt.connectAsync(app.localBrokerUrl, { reconnectPeriod: 0 });
    receiver.on('message', (topic, payload) => received.push({ topic, weight: Number(payload.toString()) }));
    await receiver.subscribeAsync('smartbin/#');
    // The embedded test broker provides protocol ACKs; it has no connection to live Ditto.
    const result = await publishFleet({ fleet, broker: app.localBrokerUrl, publish: true, steps: 2, rate: 100, maxInflight: 2 });
    assert.equal(result.acknowledged_messages, 6); assert.equal(result.database_persistence_verified, false);
    const deadline = Date.now() + 2000;
    while (received.length < 6 && Date.now() < deadline) await new Promise(resolve => setTimeout(resolve, 10));
    assert.equal(received.length, 6);
    assert.equal(new Set(received.map(value => value.topic)).size, 3);
    assert.ok(received.every(value => value.topic.startsWith('smartbin/wh-001/') && Number.isFinite(value.weight)));
    for (const topic of new Set(received.map(value => value.topic))) assert.equal(new Set(received.filter(value => value.topic === topic).map(value => value.weight)).size, 1);
    entries[0].attributes.isSynthetic = false;
    await writeFile(fleet, entries.map(value => JSON.stringify(value)).join('\n'));
    await assert.rejects(publishFleet({ fleet }), /synthetic fleet/);
  } finally {
    if (receiver) await receiver.endAsync(true);
    await app.close();
    const resolved = await realpath(directory), base = await realpath(tmpdir());
    const within = relative(base, resolved);
    assert.ok(!within.startsWith('..') && !isAbsolute(within) && resolved.includes('smartbin-publisher-'));
    await rm(resolved, { recursive: true });
  }
});
