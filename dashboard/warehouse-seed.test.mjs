import test from 'node:test';
import assert from 'node:assert/strict';
import {binCount,binId,demoConfiguration,projectBins,warehouseCount,warehouseLayout,warehouseMapping,warehouseSites} from './public/warehouse-seed.mjs';

const source = demoConfiguration().bins.map((bin,index) => ({
  id:bin.binId, capacityKg:bin.capacityKg, alertThresholdPercent:bin.alertThresholdPercent,
  weightKg:index===1 ? 0 : index===2 ? null : index+1,
  hasReading:index!==2, receivedAt:index===2 ? null : '2026-01-01T12:00:00.000Z', source:'test',
}));

test('150 seeded maps are reproducible bijections and only Warehouse 1 is the source',()=>{
  const keys=new Set();
  for(let warehouse=1;warehouse<=warehouseCount;warehouse++) {
    const actual=warehouseMapping(warehouse);
    assert.deepEqual(actual,warehouseMapping(warehouse));
    assert.equal(new Set(actual.map(bin=>bin.sourceId)).size,binCount);
    assert.deepEqual(actual.map(bin=>bin.id),source.map(bin=>bin.id));
    assert.ok(actual.every(bin=>warehouse===1 ? bin.id===bin.sourceId&&bin.offsetGrams===0 :
      Math.abs(bin.offsetGrams)>=20 && Math.abs(bin.offsetGrams)<=300));
    keys.add(actual.map(bin=>bin.sourceId).join(','));
  }
  assert.equal(keys.size,warehouseCount);
});

test('copies follow source readings with the same gram offset, capacity, and receipt time',()=>{
  const before=projectBins(source,69);
  const reading=before.find(bin=>bin.sourceId===binId(0));
  const missing=before.find(bin=>bin.sourceId===binId(2));
  assert.equal(missing.weightKg,null);
  assert.equal(missing.status,'awaiting-reading');
  const updated=source.map((bin,i)=>i===0 ? {...bin,weightKg:9,receivedAt:'2026-01-01T12:00:10.000Z'} : bin);
  const after=projectBins(updated,69).find(bin=>bin.id===reading.id);
  assert.equal(after.capacityKg,source[0].capacityKg);
  assert.equal(after.receivedAt,updated[0].receivedAt);
  assert.equal(after.weightKg,(9000+reading.offsetGrams)/1000);
  assert.equal(after.status,'over-capacity');
  assert.equal(projectBins(source,1)[0],source[0]);
});

test('the seeded geometry covers all warehouses, five zones and three equipment types',()=>{
  const sites=warehouseSites();
  assert.equal(new Set(sites.map(site=>site.number)).size,150);
  assert.deepEqual(sites,warehouseSites());
  assert.ok(new Set(sites.map(site=>site.angle)).size>100);
  const first=warehouseLayout(source,1), other=warehouseLayout(projectBins(source,69),69);
  assert.notDeepEqual(first,other);
  for(const layout of [first,other]) {
    assert.equal(layout.length,150);
    for(let zone=0;zone<5;zone++) assert.equal(layout.filter(bin=>bin.zone===zone).length,30);
    assert.equal(new Set(layout.map(bin=>bin.kind)).size,3);
    assert.ok(layout.some(bin=>bin.shelf&&bin.y>1));
    assert.ok(layout.filter(bin=>bin.kind==='Floor skip').every(bin=>bin.y===0));
  }
});
