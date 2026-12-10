
import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createIndustrialGlobe,globeWarehouses,isIndiaLand} from './public/industrial-globe.mjs';
import {industrialLayout} from './public/industrial-layout.mjs';
import {forkliftCycle} from './public/industrial-forklifts.mjs';
import {demoConfiguration,projectBins,warehouseCount} from './public/warehouse-seed.mjs';

const source=demoConfiguration().bins.map(bin=>({...bin,id:bin.binId,hasReading:false}));

test('the India map provides 150 separated demo sites on land in every fleet',()=>{
  const sites=globeWarehouses();
  assert.deepEqual(sites,globeWarehouses());
  assert.deepEqual(globeWarehouses(12),sites.slice(0,12));
  assert.deepEqual(sites.map(site=>site.number),Array.from({length:warehouseCount},(_,i)=>i+1));
  assert.equal(isIndiaLand(83,12),false);
  assert.equal(isIndiaLand(85.32,27.71),false);
  for(const [index,site] of sites.entries()) {
    assert.ok(isIndiaLand(site.longitude,site.latitude));
    assert.ok(Math.abs(site.unit.length()-1)<1e-9);
    assert.ok(sites.slice(0,index).every(other=>site.unit.distanceTo(other.unit)>.018));
  }
  const map=createIndustrialGlobe(12);
  assert.equal(map.warehouseCount,12);
  assert.ok(map.pickMeshes.every(mesh=>mesh.count===12));
  assert.ok(map.marker(12));
  assert.equal(map.marker(13),undefined);
  map.dispose();
});

test('all interiors assign every bin and keep their forklift lanes outside storage',()=>{
  const footprints=new Set(),families=new Set();
  for(let number=1;number<=warehouseCount;number++) {
    const bins=projectBins(source,number);
    const plan=industrialLayout(bins,number);
    assert.equal(plan.positions.filter(Boolean).length,150);
    assert.deepEqual(plan,industrialLayout(bins,number));
    assert.deepEqual(plan.zones.slice(0,5).map((_,zone)=>plan.positions.filter(bin=>bin.zone===zone).length),[30,30,30,30,30]);
    assert.ok(plan.positions.some(bin=>bin.y>1));
    assert.equal(new Set(plan.positions.map(bin=>bin.kind)).size,3);
    const storageEdge=Math.max(...plan.positions.map(bin=>Math.abs(bin.x)+Math.hypot(bin.width,bin.depth)/2));
    for(const route of plan.routes) {
      for(const point of route.points) {
        assert.ok(Math.abs(point.x)-1>storageEdge);
        assert.ok(Math.abs(point.z)<plan.depth/2-2.6);
      }
      assert.ok(route.points.every(point=>Math.sign(point.x)===Math.sign(route.points[0].x)));
    }
    assert.notEqual(Math.sign(plan.routes[0].points[0].x),Math.sign(plan.routes[1].points[0].x));
    footprints.add(JSON.stringify([plan.width,plan.depth,plan.zones]));
    families.add(plan.summary);
  }
  assert.equal(footprints.size,150);
  assert.equal(families.size,6);
});

test('forklift cycles pick up with low forks and deliver a carried pallet at the configured station',()=>{
  const plan=industrialLayout(source,1);
  for(const route of plan.routes) {
    const cycle=forkliftCycle(route);
    const states=Array.from({length:Math.ceil(cycle.duration*40)},(_,i)=>cycle.at(i/40));
    const pickup=states.find(state=>state.phase==='Collecting');
    const lift=states.filter(state=>state.phase==='Lifting');
    const carry=states.find(state=>state.phase==='Carrying');
    const deposit=states.find(state=>state.phase==='Depositing');
    assert.ok(pickup.beforePickup&&!pickup.loaded);
    assert.ok(lift.at(-1).fork>lift[0].fork && lift[0].loaded);
    assert.ok(carry.loaded);
    assert.ok(deposit.loaded&&deposit.fork>carry.fork);
    assert.deepEqual({x:pickup.x,z:pickup.z},route.points[route.pickupIndex]);
    assert.deepEqual({x:deposit.x,z:deposit.z},route.points[route.dropIndex]);
    assert.ok(states.some(state=>state.phase==='Lowering'&&!state.loaded));
    assert.deepEqual(cycle.at(cycle.duration),cycle.at(0));
  }
});
