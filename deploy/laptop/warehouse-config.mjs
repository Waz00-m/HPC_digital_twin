import {readFile,writeFile,copyFile,rename,constants} from 'node:fs/promises';
import {demoConfiguration, sourceWarehouse, binId, binCount} from '../../dashboard/public/warehouse-seed.mjs';

const output = process.argv[2];
if (!output) throw new Error('Provide the local demo configuration path.');
let existing;
try {
  existing = JSON.parse(await readFile(output, 'utf8'));
} catch (error) {
  if (error.code !== 'ENOENT') throw error;
}
const legacyDemo = existing?.bins?.length === binCount && existing.bins.every((bin,index) => {
  const i = index + 1;
  const initial = i % 19 === 0 ? undefined : i % 13 === 0 ? 55 : i % 7 === 0 ? 46 : 10 + (i % 31);
  return bin.binId === binId(index) && bin.warehouseId === sourceWarehouse &&
    bin.capacityKg === 50 && bin.alertThresholdPercent === 85 && bin.initialWeightKg === initial &&
    bin.mqttTopic === 'smartbin/' + sourceWarehouse + '/' + bin.binId + '/weight';
});
if (legacyDemo) {
  const backup = output + '.uniform.bak';
  try { await copyFile(output, backup, constants.COPYFILE_EXCL); }
  catch (error) { if(error.code !== 'EEXIST') throw error; }
  const draft = output + '.' + process.pid + '.tmp';
  await writeFile(draft, JSON.stringify(demoConfiguration({seedReadings:false}), null, 2) + '\n', {flag:'wx'});
  await rename(draft, output);
} else if (!existing) {
  await writeFile(output, JSON.stringify(demoConfiguration({seedReadings:false}), null, 2) + '\n', {flag:'wx'});
}
