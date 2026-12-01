import { readFile, writeFile } from 'node:fs/promises';
import { createDittoClient } from '../shared/ditto-client.mjs';

const client = createDittoClient();
const connectionId = process.env.SMARTBIN_MQTT_CONNECTION_ID || (client.namespace === 'smartbin' ? 'smartbin-native-mqtt' : client.namespace + '-native-mqtt');
if (!/^[A-Za-z0-9_.-]+$/.test(connectionId)) throw new Error('Use a valid MQTT connection identity.');
const importedThings = await client.readThings({ refresh: true });
const hasAluminiumDemo = importedThings.some(thing => thing.attributes?.type === 'SmartBin' && thing.attributes?.isDemo === true);
const bins = importedThings.filter(thing => thing.attributes?.type === 'SmartBin' &&
  (hasAluminiumDemo ? thing.attributes?.isDemo === true : true));
if (!bins.length) throw new Error('Import the ontology before configuring MQTT.');
const incomingScript = (await readFile(new URL('./incoming-mapping.js', import.meta.url), 'utf8')).replace('"__NAMESPACE__"', JSON.stringify(client.namespace));
const sourcesByArea = new Map();
for (const bin of bins) {
  const a = bin.attributes, expected = 'smartbin/' + a.warehouseId + '/' + a.binId + '/weight';
  if (a.mqttTopic !== expected || bin.thingId !== client.namespace + ':' + a.binId || !/^[A-Za-z0-9_.-]+$/.test(a.binId)) throw new Error('Invalid imported MQTT identity for ' + bin.thingId);
  const subject = 'smartbin-mqtt:' + a.warehouseId;
  const policy = await client.request('/policies/' + encodeURIComponent(bin.policyId || bin.thingId));
  policy.entries.SMARTBIN_MQTT = { subjects: { [subject]: { type: 'Native MQTT load readings for ' + a.binId } },
    resources: { 'thing:/features/load': { grant: ['READ', 'WRITE'], revoke: [] } } };
  await client.request('/policies/' + encodeURIComponent(bin.policyId || bin.thingId), { method: 'PUT', body: policy });
  if (!sourcesByArea.has(a.warehouseId)) sourcesByArea.set(a.warehouseId, { address: 'smartbin/' + a.warehouseId + '/+/weight', subject,
    filter: 'smartbin/' + a.warehouseId + '/{{ thing:name }}/weight' });
}
// Ditto's default connection source limit is four. Combine area-scoped
// subscriptions in groups while retaining a matching policy subject/filter.
const areaSources = [...sourcesByArea.values()];
const sources = [];
for (let index = 0; index < areaSources.length; index += 2) {
  const group = areaSources.slice(index, index + 2);
  sources.push({ addresses: group.map(item => item.address), consumerCount: 1, qos: 1,
    authorizationContext: group.map(item => item.subject), payloadMapping: ['smartbin-weight'],
    enforcement: { input: '{{ source:address }}', filters: group.map(item => item.filter) } });
}
if (sources.length > 4) throw new Error('The aluminium demo requires more than four MQTT sources; group additional areas before configuring Ditto.');
const connection = { id: connectionId, name: 'Aluminium plant demo native MQTT', connectionType: 'mqtt', connectionStatus: 'open',
  uri: process.env.MQTT_DITTO_URI || 'tcp://smartbin-mqtt:1883', clientCount: 1, failoverEnabled: true, sources, targets: [],
  specificConfig: { clientId: 'ditto-' + connectionId, cleanSession: 'false' },
  mappingDefinitions: { 'smartbin-weight': { mappingEngine: 'JavaScript', options: { incomingScript, outgoingScript: 'function mapFromDittoProtocolMsg() { return null; }' } } } };
await client.request('/connections/' + connection.id, { method: 'PUT', body: connection, admin: true });
await writeFile(new URL('./native-connection.json', import.meta.url), JSON.stringify(connection, null, 2) + '\n');
console.log('Configured Ditto native MQTT for ' + bins.length + ' aluminium demo bins across ' + sources.length + ' area-scoped sources.');
console.log('Inspect native MQTT connection ' + connection.id + ' through the configured Ditto origin (DevOps authentication).');
