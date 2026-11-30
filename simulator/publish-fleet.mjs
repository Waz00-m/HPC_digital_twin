// Optional bounded load generator. Plan-only unless --publish is explicit.
import { createReadStream } from 'node:fs';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';
import { resolve } from 'node:path';
import { parseArgs } from 'node:util';
import { createHash } from 'node:crypto';
import mqtt from 'mqtt';

async function* bins(path) {
  const input = createInterface({ input: createReadStream(path), crlfDelay: Infinity });
  try {
    for await (const line of input) {
      if (!line.trim()) continue;
      const item = JSON.parse(line), attrs = item.attributes;
      if (attrs?.type === 'Warehouse') continue;
      if (attrs?.type !== 'SmartBin' || attrs.isSynthetic !== true ||
          !/^[A-Za-z0-9_.-]+$/.test(attrs.binId) || !/^[A-Za-z0-9_.-]+$/.test(attrs.warehouseId) ||
          item.thingId !== 'smartbin-scale:' + attrs.binId ||
          attrs.mqttTopic !== 'smartbin/' + attrs.warehouseId + '/' + attrs.binId + '/weight' ||
          typeof attrs.capacityKg !== 'number' || !Number.isFinite(attrs.capacityKg) || attrs.capacityKg <= 0) {
        throw new Error('Use a validated synthetic fleet.jsonl; no physical identities are accepted by this load generator.');
      }
      yield attrs;
    }
  } finally { input.close(); }
}

export async function publishFleet({ fleet, broker = 'mqtt://127.0.0.1:1884', steps = 1,
    rate = 20, maxInflight = 16, publish = false, allowLargeFleet = false, seed = 42 }) {
  for (const [name, value, max] of [['steps', steps, 3600], ['rate', rate, 1000000], ['maxInflight', maxInflight, 1024]]) {
    if (!Number.isInteger(value) || value < 1 || value > max) throw new Error(name + ' is outside its bounded whole-number range.');
  }
  const url = new URL(broker);
  if (!['mqtt:', 'mqtts:'].includes(url.protocol)) throw new Error('Use mqtt or mqtts for the broker.');
  let count = 0;
  const identities = new Set();
  for await (const attrs of bins(fleet)) {
    if (identities.has(attrs.binId) || count >= 1000000) throw new Error('Duplicate identity or fleet exceeds the one-million-bin plan bound.');
    identities.add(attrs.binId); count++;
  }
  if (!count) throw new Error('No bins in the generated fleet.');
  const plan = { bins: count, planned_messages: count * steps, target_messages_per_second: rate,
    max_inflight: maxInflight, dry_run: !publish, database_persistence_verified: false,
    acknowledgement: 'MQTT broker PUBACK only. Ditto and database persistence require separate verification.' };
  if (!publish) return plan;
  if (count > 150 && !allowLargeFleet) throw new Error('Large live load requires --allow-large-fleet. Use plan-only or the offline-scale Python profile on the laptop.');
  const client = await mqtt.connectAsync(broker, { reconnectPeriod: 0, connectTimeout: 5000, clean: true,
    clientId: 'smartbin-load-' + Math.random().toString(16).slice(2) });
  let acknowledged = 0, sent = 0, failure;
  client.on('error', error => { failure = error; });
  const pending = new Set();
  const started = performance.now();
  try {
    for (let step = 0; step < steps; step++) {
      for await (const attrs of bins(fleet)) {
        if (failure) throw failure;
        const delay = started + sent * 1000 / rate - performance.now();
        if (delay > 1) await new Promise(resolve => setTimeout(resolve, delay));
        const hash = createHash('sha256').update(String(seed) + ':smartbin-scale:' + attrs.binId).digest();
        const weight = Number((attrs.capacityKg * (.2 + hash.readUInt32BE(0) % 10000 / 10000)).toFixed(6));
        let operation, timer;
        const deadline = new Promise((_, reject) => { timer = setTimeout(() => reject(new Error('MQTT broker acknowledgement timed out.')), 15000); });
        operation = Promise.race([client.publishAsync(attrs.mqttTopic, String(weight), { qos: 1, retain: false }), deadline])
          .then(() => { acknowledged++; }).catch(error => { failure = error; }).finally(() => { clearTimeout(timer); pending.delete(operation); });
        sent++;
        pending.add(operation);
        if (pending.size >= maxInflight) await Promise.race(pending);
      }
    }
    await Promise.all(pending);
    if (failure) throw failure;
    const elapsed = (performance.now() - started) / 1000;
    return { ...plan, acknowledged_messages: acknowledged, elapsed_seconds: elapsed,
      measured_broker_ack_per_second: acknowledged / elapsed };
  } finally { await client.endAsync(true); }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  try {
    const { values } = parseArgs({ options: { fleet: { type: 'string' }, broker: { type: 'string' },
      steps: { type: 'string', default: '1' }, rate: { type: 'string', default: '20' },
      'max-inflight': { type: 'string', default: '16' }, publish: { type: 'boolean', default: false },
      'allow-large-fleet': { type: 'boolean', default: false } } });
    if (!values.fleet) throw new Error('Pass --fleet path/to/fleet.jsonl. Omit --publish to inspect the plan.');
    console.log(JSON.stringify(await publishFleet({ fleet: values.fleet, broker: values.broker,
      steps: Number(values.steps), rate: Number(values.rate), maxInflight: Number(values['max-inflight']),
      publish: values.publish, allowLargeFleet: values['allow-large-fleet'] }), null, 2));
  } catch (error) { console.error(error.message); process.exitCode = 1; }
}
