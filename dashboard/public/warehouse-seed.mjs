export const masterSeed = 'industrial-smartbin-v1';
export const warehouseCount = 150;
export const binCount = 150;
export const sourceWarehouse = 'warehouse-demo-150';
export const binId = index => 'bin-' + String(index + 1).padStart(3, '0');

export function randomStream(...parts) {
  let state = 2166136261;
  for (const character of [masterSeed, ...parts].join(':')) {
    state = Math.imul(state ^ character.charCodeAt(0), 16777619) >>> 0;
  }
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let value = Math.imul(state ^ (state >>> 15), state | 1);
    value ^= value + Math.imul(value ^ (value >>> 7), value | 61);
    return ((value ^ (value >>> 14)) >>> 0) / 4294967296;
  };
}

export function shuffle(items, random) {
  const result = [...items];
  for (let i = result.length - 1; i > 0; i--) {
    const j = Math.floor(random() * (i + 1));
    [result[i], result[j]] = [result[j], result[i]];
  }
  return result;
}

const range = count => Array.from({length:count}, (_, index) => index);
const indices = range(binCount);

export function warehouseMapping(number) {
  if (!Number.isInteger(number) || number < 1 || number > warehouseCount) {
    throw new RangeError('Choose Warehouse 1â€“150.');
  }
  const order = number === 1 ? indices : shuffle(indices, randomStream('mapping', number));
  return order.map((sourceIndex, index) => {
    const random = randomStream('weight', number, sourceIndex);
    const grams = 20 + Math.floor(random() * 281);
    return {id:binId(index), sourceId:binId(sourceIndex), offsetGrams:number === 1 ? 0 : grams * (random() < .5 ? -1 : 1)};
  });
}

export function projectBins(source, number) {
  const byId = new Map(source.map(bin => [bin.id, bin]));
  return warehouseMapping(number).map(mapping => {
    const original = byId.get(mapping.sourceId);
    if (!original) throw new Error('Warehouse 1 is missing ' + mapping.sourceId + '.');
    if (number === 1) return original;
    const hasReading = original.hasReading && Number.isFinite(original.weightKg);
    const weightKg = hasReading ? Math.max(0, Math.round((original.weightKg + mapping.offsetGrams / 1000) * 100000) / 100000) : null;
    const capacityKg = original.capacityKg;
    const threshold = original.alertThresholdKg ?? (original.alertThresholdPercent == null ? null : capacityKg * original.alertThresholdPercent / 100);
    const status = !hasReading ? 'awaiting-reading' :
      weightKg > capacityKg ? 'over-capacity' :
      threshold == null ? 'unconfigured' :
      weightKg >= threshold ? 'attention' : 'normal';
    return { ...mapping, hasReading, weightKg, capacityKg, status,
      weightPercent:hasReading ? weightKg / capacityKg * 100 : null,
      alertThresholdKg:threshold, alertThresholdPercent:original.alertThresholdPercent,
      receivedAt:original.receivedAt, source:original.source };
  });
}

export function demoConfiguration({seedReadings = true} = {}) {
  const random = randomStream('demo-capacities');
  const capacities = shuffle([
    ...range(60).map(() => 5 + Math.floor(random() * 40)),
    ...range(54).map(() => 60 + Math.floor(random() * 89) * 5),
    ...range(36).map(() => 600 + Math.floor(random() * 49) * 50),
  ], random);
  capacities[0] = 5;
  capacities[149] = 3000;
  return {bins:capacities.map((capacityKg, index) => {
    const id = binId(index);
    const fraction = index % 13 === 0 ? 1.08 : index % 7 === 0 ? .92 : .18 + .56 * random();
    return { binId:id, warehouseId:sourceWarehouse, capacityKg, alertThresholdPercent:85,
      mqttTopic:'smartbin/' + sourceWarehouse + '/' + id + '/weight',
      ...(!seedReadings || index % 19 === 18 ? {} : {initialWeightKg:Math.round(capacityKg * fraction * 100) / 100}) };
  })};
}

export function warehouseSites() {
  const random = randomStream('grounds');
  return shuffle(range(warehouseCount), random).map((cell, index) => ({
    number:index + 1,
    x:(cell % 15 - 7) * 8 + (random() - .5) * 2.2,
    z:(Math.floor(cell / 15) - 4.5) * 9 + (random() - .5) * 2.3,
    angle:random() * Math.PI * 2,
    width:3.1 + random() * 1.4,
    depth:2.4 + random() * 1.2,
    height:1.2 + random() * .85,
  }));
}

export const zoneCenters = [-15, -7.5, 0, 7.5, 15];
export function warehouseLayout(bins, number) {
  const random = randomStream('interior', number);
  const positions = [];
  const order = shuffle(indices, random);
  for (let zone = 0; zone < 5; zone++) {
    const first = zone * 30;
    const rowLengths = shuffle([8,10,12], random);
    const rowCenters = [-1.99, 0, 1.99].map(center => center + (random() - .5) * .17);
    const rowOffsets = rowLengths.map(length => (random() - .5) * (length === 12 ? .45 : 1.8));
    let row = 0;
    let rowStart = 0;
    for (let slot = 0; slot < 30; slot++) {
      if (slot === rowStart + rowLengths[row]) rowStart += rowLengths[row++];
      const index = order[first + slot];
      const {capacityKg} = bins[index];
      const kind = capacityKg < 60 ? 'Shelf tote' : capacityKg < 600 ? 'Pallet bin' : 'Floor skip';
      const shape = kind === 'Shelf tote' ? [.63,.48,.55] : kind === 'Pallet bin' ? [1.05,.77,.87] : [1.43,1.06,1.10];
      const [width,height,depth] = shape.map(size => size * (.91 + random() * .16));
      const column = slot - rowStart;
      const angle = (random() - .5) * (kind === 'Floor skip' ? .36 : .78);
      const x = (column - (rowLengths[row] - 1) / 2) * 2.08 + rowOffsets[row] + (random() - .5) * .26;
      const z = zoneCenters[zone] + rowCenters[row] + (random() - .5) * .21;
      positions[index] = {x,z,y:kind === 'Floor skip' ? 0 : .16,zone,kind,width,height,depth,angle};
      if (kind === 'Shelf tote' && column % 2 === 1) {
        const previous = positions[order[first + slot - 1]];
        if (previous.kind === kind && (random() < .75 || slot === 1)) {
          Object.assign(positions[index], {x:previous.x,z:previous.z,y:1.12,angle:previous.angle,shelf:true});
          previous.shelf = true;
        }
      }
    }
  }
  return positions;
}
