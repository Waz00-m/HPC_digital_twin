const tonnes = new Intl.NumberFormat(undefined, {maximumFractionDigits: 8});
const kilograms = new Intl.NumberFormat(undefined, {maximumFractionDigits: 5});
const grams = new Intl.NumberFormat(undefined, {maximumFractionDigits: 2});

export function formatBinWeight(weightKg, capacityKg) {
  if (capacityKg >= 1000) return tonnes.format(weightKg / 1000) + ' t';
  if (capacityKg > 0 && capacityKg < 1) return grams.format(weightKg * 1000) + ' g';
  return kilograms.format(weightKg) + ' kg';
}
