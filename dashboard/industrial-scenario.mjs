import { compareOperations } from '../simulation/operations.mjs';
import { binCount, binId, projectBins, sourceWarehouse, warehouseCount } from './public/warehouse-seed.mjs';

const inputFields = ['warehouseNumber', 'purpose', 'horizonMinutes', 'rateKgPerMinute', 'delayMinutes'];

function validateInput(input) {
  if (!input || typeof input !== 'object' || Array.isArray(input)) throw new Error('Provide an industrial scenario.');
  if (Object.keys(input).some(key => !inputFields.includes(key))) throw new Error('An industrial scenario field is unknown.');
  const { warehouseNumber, purpose, horizonMinutes, rateKgPerMinute, delayMinutes } = input;
  if (!Number.isInteger(warehouseNumber) || warehouseNumber < 1 || warehouseNumber > warehouseCount) {
    throw new Error('Choose Warehouse 1 to ' + warehouseCount + '.');
  }
  if (!['collection', 'inventory'].includes(purpose)) throw new Error('Choose Collection or Inventory.');
  if (!Number.isFinite(horizonMinutes) || !Number.isInteger(horizonMinutes * 4) || horizonMinutes < 5 || horizonMinutes > 240) {
    throw new Error('Duration must be 5 to 240 minutes in 0.25-minute increments.');
  }
  if (!Number.isFinite(delayMinutes) || !Number.isInteger(delayMinutes * 4) || delayMinutes < 0 || delayMinutes > horizonMinutes) {
    throw new Error('Delay must be within the scenario duration in 0.25-minute increments.');
  }
  if (!Number.isFinite(rateKgPerMinute) || rateKgPerMinute < 0 || rateKgPerMinute > 10000) {
    throw new Error('Demand must be 0 to 10,000 kg/min per bin.');
  }
  return { warehouseNumber, purpose, horizonMinutes, rateKgPerMinute, delayMinutes };
}

function currentBins(fleet, warehouseNumber) {
  const source = fleet.bins.filter(bin => bin.warehouseId === sourceWarehouse).sort((a, b) => a.id.localeCompare(b.id));
  if (source.length !== binCount || source.some((bin, index) =>
    bin.id !== binId(index) || !Number.isFinite(bin.capacityKg) || bin.capacityKg <= 0)) {
    throw new Error('The industrial scenario needs the configured Warehouse 1 fleet of ' + binCount + ' bins.');
  }
  return projectBins(source, warehouseNumber);
}

function scenarioAlert(bin, purpose) {
  if (purpose === 'inventory') return 20;
  const configured = bin.alertThresholdPercent;
  return Number.isFinite(configured) && configured > 10 && configured <= 99 ? configured : 85;
}

function projectedStatus(percent, threshold, purpose) {
  if (purpose === 'inventory') {
    if (percent <= 0) return 'stockout';
    return percent <= threshold ? 'attention' : 'normal';
  }
  if (percent >= 100) return 'over-capacity';
  return percent >= threshold ? 'attention' : 'normal';
}

function projectRun(run, current, scenarios, purpose) {
  const finalWeights = new Map(run.bins.map(bin => [bin.id, bin.weightKg]));
  const bins = current.map(bin => {
    const weightKg = finalWeights.get(bin.id) ?? null;
    const weightPercent = weightKg === null ? null : weightKg / bin.capacityKg * 100;
    return {
      id: bin.id,
      capacityKg: bin.capacityKg,
      initialWeightKg: weightKg === null ? null : bin.weightKg,
      weightKg,
      weightPercent,
      status: weightPercent === null ? 'awaiting-reading' : projectedStatus(weightPercent, scenarios.get(bin.id).alertPercent, purpose),
    };
  });
  return {
    summary: {
      lossKg: run.lossKg,
      completedJobs: run.completedServices,
      binsWithLoss: run.binsWithLoss,
      atRiskBins: bins.filter(bin => ['attention', 'stockout', 'over-capacity'].includes(bin.status)).length,
    },
    bins,
  };
}

export function previewIndustrialScenario(fleet, input) {
  const settings = validateInput(input);
  const { warehouseNumber, purpose, horizonMinutes, rateKgPerMinute, delayMinutes } = settings;
  const current = currentBins(fleet, warehouseNumber);
  const selected = current.filter(bin => bin.hasReading && Number.isFinite(bin.weightKg) && bin.weightKg >= 0);
  if (!selected.length) throw new Error('Send a valid reading for at least one bin before running a scenario.');

  // The compact overlay compares one team starting now or after a delay at nominal demand.
  const warehouseId = 'industrial-' + warehouseNumber;
  const scenarios = new Map(selected.map(bin => [bin.id, {
    id: bin.id, mode: purpose, alertPercent: scenarioAlert(bin, purpose), rateKgPerMinute, serviceMinutes: 2,
  }]));
  const result = compareOperations(
    { readAt: fleet.readAt, bins: selected.map(bin => ({ ...bin, warehouseId })) },
    { kind: 'operations', name: 'Industrial Warehouse ' + warehouseNumber, warehouseId, horizonMinutes, delayMinutes,
      variabilityPercent: 0, runs: 1, bins: [...scenarios.values()] },
    { maxBins: binCount },
  );
  const immediate = projectRun(result.comparisons.find(policy => policy.id === 'deadline').baseline, current, scenarios, purpose);
  const delayed = projectRun(result.delayed, current, scenarios, purpose);
  const first = result.recommendation;
  return {
    ...settings,
    previewOnly: true,
    startingReadAt: result.startingReadAt,
    eligibleBins: selected.length,
    totalBins: current.length,
    initialExcessKg: result.initialExcessKg,
    firstIntervention: first ? {
      binId: first.binId,
      minute: first.departAt,
      completeMinute: first.completeAt,
      action: purpose === 'collection' ? 'empty' : 'replenish',
    } : null,
    baseline: immediate.summary,
    delayed: delayed.summary,
    bins: immediate.bins,
    delayedBins: delayed.bins,
  };
}
