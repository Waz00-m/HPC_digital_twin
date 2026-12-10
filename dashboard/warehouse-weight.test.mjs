import assert from 'node:assert/strict';
import test from 'node:test';
import {formatBinWeight} from './public/warehouse-weight.mjs';

const local = new Intl.NumberFormat(undefined, {maximumFractionDigits: 8});

test('the bin capacity selects the unit for both readings and rated capacity', () => {
  assert.equal(formatBinWeight(.1, 2000), local.format(.0001) + ' t');
  assert.equal(formatBinWeight(2000, 2000), local.format(2) + ' t');
  assert.equal(formatBinWeight(.1, 20), local.format(.1) + ' kg');
  assert.equal(formatBinWeight(.1, .5), local.format(100) + ' g');
  assert.equal(formatBinWeight(.5, .5), local.format(500) + ' g');
});

test('the capacity boundaries keep gram precision across all three units', () => {
  assert.equal(formatBinWeight(.001, .999), local.format(1) + ' g');
  assert.equal(formatBinWeight(.001, 1), local.format(.001) + ' kg');
  assert.equal(formatBinWeight(.001, 999.999), local.format(.001) + ' kg');
  assert.equal(formatBinWeight(.001, 1000), local.format(.000001) + ' t');
  assert.equal(formatBinWeight(.123456, 20), local.format(.12346) + ' kg');
  assert.equal(formatBinWeight(0, 1000), local.format(0) + ' t');
});

test('fractional grams and signed sensor readings remain visible', () => {
  assert.equal(formatBinWeight(.27905, .9), local.format(279.05) + ' g');
  assert.equal(formatBinWeight(.27905, 20), local.format(.27905) + ' kg');
  assert.equal(formatBinWeight(-.95499, 1500), local.format(-.00095499) + ' t');
});
