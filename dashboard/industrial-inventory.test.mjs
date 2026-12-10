
import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,readFile,rmdir,unlink} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {demoConfiguration} from './public/warehouse-seed.mjs';
import {advanceInventory,assignments,createInventoryService,sanitizeSource} from './industrial-inventory.mjs';
import {createDashboard} from './server.mjs';

const fleet={bins:demoConfiguration().bins.map(bin=>({...bin,id:bin.binId,
  hasReading:true,weightKg:bin.initialWeightKg??1,receivedAt:'2026-12-09T01:00:00Z'}))};
const source=sanitizeSource(fleet);

test('all warehouses have capacity-fit assignments and a stable repeat limit',()=>{
  const full=assignments(source,150);
  assert.deepEqual(assignments(source,12),full.slice(0,12));
  const catalog=new Map();
  for(const bins of full) {
    assert.equal(bins.length,150);
    assert.equal(new Set(bins.map(bin=>bin.sku.id)).size,140);
    for(const bin of bins) {
      assert.ok(bin.max>0&&bin.max*bin.sku.grams<=bin.capacityKg*1000);
      catalog.set(bin.sku.id,bin.sku.name);
    }
  }
  assert.equal(catalog.size,19212);
  assert.equal(new Set(catalog.values()).size,catalog.size);
});

test('peer replenishment transfers stock through transit and leaves source readings intact',()=>{
  const model=assignments(source,2);
  const state={hour:0,transit:[],ledger:[],sites:model.map(bins=>({
    stock:bins.map(bin=>Math.floor(bin.max*.75)),queue:[],metrics:Array(8).fill(null),
  }))};
  state.sites[1].stock[0]=0;
  const hubBefore=state.sites[0].stock[0];
  const measured=source[0].weightKg;
  advanceInventory(state,model);
  const dispatch=state.ledger.find(entry=>entry.type==='dispatch-1'&&entry.bin==='bin-001');
  assert.ok(dispatch?.quantity>0);
  const delivery=state.transit.find(order=>order.site===1&&order.index===0&&order.arrival===4);
  assert.equal(delivery.quantity,dispatch.quantity);
  assert.ok(state.sites[0].stock[0]<=hubBefore-dispatch.quantity);
  assert.equal(state.sites[1].stock[0],0);
  for(let i=0;i<3;i++) advanceInventory(state,model);
  assert.ok(state.ledger.some(entry=>entry.type==='receipt'&&entry.site===2&&entry.bin==='bin-001'&&entry.quantity===dispatch.quantity));
  assert.equal(source[0].weightKg,measured);
});

test('checkpoints reopen, scenario projections isolate state and seven days produce movement ranks',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'smartbin-inventory-'));
  const path=join(dir,'stock-v1-12.json');
  try {
    const original=createInventoryService(dir);
    const view=await original.read(12,1,source);
    const checkpoint=await readFile(path,'utf8');
    const projection=await original.preview(12,1,source,'surge');
    assert.equal(projection.bins.length,150);
    assert.equal(projection.startingHour,view.hour);
    assert.equal(await readFile(path,'utf8'),checkpoint);
    const reopened=await createInventoryService(dir).read(12,1,source);
    assert.deepEqual(reopened,view);
    assert.ok(view.fast.length&&view.slow.length);
    assert.equal(view.measured[0].receivedAt,source[0].receivedAt);
  } finally { await unlink(path).catch(()=>{});await rmdir(dir); }
});

test('industrial viewer serves sanitized inventory and rejects developer and legacy writes',async()=>{
  const app=await createDashboard({port:0,industrialHome:true,fleetProvider:async()=>fleet});
  try {
    const call=(route,body)=>fetch(app.url+route,body?{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}:undefined);
    const response=await call('/api/industrial/inventory?warehouses=12&warehouse=3');
    assert.equal(response.status,200);
    const result=await response.json();
    assert.equal(result.bins.length,150);
    assert.equal(result.measured,null);
    assert.equal(result.profiles[0].profile,'Slow handling');
    assert.ok(!('sourceId' in result.bins[0]));
    assert.equal((await call('/api/fleet')).status,404);
    assert.equal((await call('/api/action',{action:'publish'})).status,404);
    assert.equal((await call('/api/industrial/scenario',{warehouseNumber:13,warehouseLimit:12,preset:'steady'})).status,400);
    const preview=await call('/api/industrial/scenario',{warehouseNumber:3,warehouseLimit:12,preset:'delay'});
    assert.equal(preview.status,200);
    assert.equal((await preview.json()).bins.length,150);
  } finally {await app.close();}
});
