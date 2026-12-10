
import test from 'node:test';
import assert from 'node:assert/strict';
import {demoConfiguration,warehouseMapping} from './public/warehouse-seed.mjs';
import {advanceInventory,assignments,createInventoryService,sanitizeSource} from './industrial-inventory.mjs';
import {createDashboard} from './server.mjs';

const receivedAt=new Date().toISOString();
const fleet={bins:demoConfiguration().bins.map(bin=>({...bin,id:bin.binId,source:'mqtt-python',
  hasReading:true,weightKg:bin.initialWeightKg??1,receivedAt,status:'normal'}))};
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

test('source and derived warehouses wait for live telemetry and only update their mapped bins',async()=>{
  const sessionStart=new Date(Date.now()-1000).toISOString();
  const inactive=fleet.bins.map((bin,index)=>({...bin,source:index===1?'http':index===2?'mqtt-python':'demo-seed',
    receivedAt:index===2?new Date(Date.now()-2000).toISOString():receivedAt}));
  const original=createInventoryService();
  const absent=sanitizeSource({bins:inactive,ingestionStartedAt:sessionStart});
  for(const warehouse of [1,69,150]) {
    const view=await original.read(150,warehouse,absent);
    assert.equal(view.reportingBins,0);
    assert.equal(view.bins.length,150);
    assert.ok(view.bins.every(bin=>bin.weightKg===null&&!bin.hasReading));
  }
  await assert.rejects(original.preview(150,69,absent,'surge'),/first Warehouse 1 reading/);

  const send=(weight,sourceName='udp-python')=>sanitizeSource({ingestionStartedAt:sessionStart,
    bins:inactive.map(bin=>bin.id==='bin-070'?{...bin,source:sourceName,weightKg:weight}:bin)});
  const incoming=send(.27905);
  const target=warehouseMapping(69).find(bin=>bin.sourceId==='bin-070');
  const sourceView=await original.read(150,1,incoming);
  const peer=await original.read(150,69,incoming);
  assert.equal(sourceView.bins[69].weightKg,.27905);
  assert.equal(peer.bins.filter(bin=>bin.hasReading).length,1);
  const copied=peer.bins.find(bin=>bin.id===target.id);
  assert.equal(copied.weightKg,Math.max(0,Math.round((.27905+target.offsetGrams/1000)*100000)/100000));
  assert.equal(copied.receivedAt,receivedAt);
  assert.equal(copied.quantity,null);

  const update=send(-.95499,'mqtt-python');
  const result=await original.read(150,1,update);
  assert.equal(result.bins[69].weightKg,-.95499);
  assert.equal(result.bins[69].status,'attention');
  assert.ok(result.fast.length);
  const projection=await original.preview(150,69,update,'surge');
  assert.equal(projection.eligibleBins,1);
  assert.deepEqual(await original.read(150,1,update),result);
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
    assert.equal(result.reportingBins,150);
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
