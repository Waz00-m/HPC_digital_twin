// Publishes explicitly fictional readings for the aluminium plant demo.
// Kept beside simulator/node_modules so it can resolve the installed mqtt package.
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { resolve, dirname } from 'node:path';
import mqtt from 'mqtt';
import { createDittoClient } from '../shared/ditto-client.mjs';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export async function publishAluminiumDemo({ broker = process.env.MQTT_BROKER_URL || 'mqtt://127.0.0.1:1884', onlyMissing = false } = {}) {
  const fixture = JSON.parse(await readFile(resolve(root, 'ontology/aluminium-foundry/demo-readings.json'), 'utf8'));
  const bins = (await createDittoClient().readThings({ refresh: true }))
    .filter(thing => thing.attributes?.type === 'SmartBin' && thing.attributes?.isDemo === true);
  const byId = new Map(bins.map(thing => [thing.attributes.binId, thing.attributes]));
  if (bins.length !== fixture.readings.length) throw new Error('Imported aluminium demo bins do not match demo-readings.json.');
  if (new Set(fixture.readings.map(reading => reading.binId)).size !== fixture.readings.length) throw new Error('Duplicate bin ID in demo-readings.json.');
  const thingsById = new Map(bins.map(thing => [thing.attributes.binId, thing]));
  const messages = fixture.readings.filter(reading => {
    if (!onlyMissing) return true;
    const raw = thingsById.get(reading.binId)?.features?.load?.properties;
    return !Number.isFinite(raw?.weightKg) || raw.weightKg !== reading.weightKg || raw.simulated !== true ||
      raw.sourceSystem !== 'aluminium-plant-demo';
  }).map(reading => {
    const bin = byId.get(reading.binId);
    if (!bin || bin.evidenceStatus !== 'illustrative' || !Number.isFinite(reading.weightKg) || reading.weightKg < 0 ||
        reading.weightKg > 2000000 || !bin.mqttTopic) {
      throw new Error('Invalid fictional reading or ontology mapping for ' + reading.binId + '.');
    }
    return { topic: bin.mqttTopic, payload: JSON.stringify({ binId: bin.binId, warehouseId: bin.warehouseId,
      weightKg: reading.weightKg, timestamp: new Date().toISOString(), simulated: true,
      observationMode: 'simulated', sourceSystem: 'aluminium-plant-demo' }) };
  });
  if (!messages.length) return { published: 0, unit: fixture.unit, simulated: true, skipped: 'All demo bins already have a reading.' };
  const client = await mqtt.connectAsync(broker, { reconnectPeriod: 0, connectTimeout: 10000,
    clientId: 'aluminium-demo-' + Math.random().toString(16).slice(2), clean: true });
  try {
    for (const message of messages) await client.publishAsync(message.topic, message.payload, { qos: 1, retain: false });
  } finally { await client.endAsync(true); }
  return { published: messages.length, unit: fixture.unit, simulated: true,
    acknowledgement: 'MQTT broker PUBACK; Ditto/history persistence is checked separately.' };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try { console.log(JSON.stringify(await publishAluminiumDemo(), null, 2)); }
  catch (error) { console.error(error.message); process.exitCode = 1; }
}
