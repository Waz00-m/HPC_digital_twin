import fs from 'node:fs';
import assert from 'node:assert/strict';
import * as THREE from '../dist/assets/three.module.min.js';
import { entranceOffset } from '../dist/motion.js';
import { createProcessModel, animateProcessModel, createCoil } from '../dist/models.js';
import { createStageClock } from '../dist/exhibit-clock.js';
const root=new URL('../',import.meta.url);
const source=fs.readFileSync(new URL('dist/energy.js',root),'utf8');
assert.equal(entranceOffset(0),12);
assert.equal(entranceOffset(.7),0);
assert.equal(entranceOffset(.2,.3),12);
assert.ok(entranceOffset(.2)>entranceOffset(.4));
assert.ok(entranceOffset(.4)>entranceOffset(.6));
assert.equal(entranceOffset(3,.44,.7,16),0);
const modelSource=source.slice(source.indexOf('const tasks='),source.indexOf('function updateSchedule'));
const {tasks,taskCost,solveSchedule}=new Function(modelSource+';return {tasks,taskCost,solveSchedule};')();
assert.equal(tasks.reduce((n,t)=>n+t.kw*t.slots/4,0),463.75);
let cases=0;
for(const peak of [[1,3],[3,5]])for(const rate of [2,6,12]){
  const result=solveSchedule(rate,peak);let previous=0,measuredCost=0;
  result.starts.forEach((start,i)=>{assert.ok(start>=previous);assert.ok(Number.isInteger(start));previous=start+tasks[i].slots;assert.ok(previous<=32);measuredCost+=taskCost(tasks[i],start,rate,peak);});
  assert.ok(Math.abs(result.cost-measuredCost)<1e-8);
  // Independent exhaustive enumeration verifies the dynamic program's optimum.
  let exhaustive=Infinity;
  for(let a=0;a<=13;a++)for(let b=a+5;b<=18;b++)for(let c=b+3;c<=21;c++)for(let d=c+8;d<=29;d++){
    const starts=[a,b,c,d];let cost=0;
    for(let i=0;i<4;i++)for(let slot=starts[i];slot<starts[i]+tasks[i].slots;slot++)cost+=tasks[i].kw/4*rate*(slot/4>=peak[0]&&slot/4<peak[1]?2.2:1);
    exhaustive=Math.min(exhaustive,cost);
  }
  assert.ok(Math.abs(result.cost-exhaustive)<1e-8);cases++;
}
// Build every real Three.js model without requiring a GPU.
let meshCount=0;
for(let index=0;index<9;index++){
 const group=createProcessModel(index);assert.ok(group.children.length>0);
 group.updateMatrixWorld(true);const bounds=new THREE.Box3().setFromObject(group);assert.ok(!bounds.isEmpty());
 assert.ok([bounds.min.x,bounds.min.y,bounds.min.z,bounds.max.x,bounds.max.y,bounds.max.z].every(Number.isFinite));
 group.traverse(obj=>{if(obj.isMesh){meshCount++;assert.ok(obj.geometry.attributes.position.count>0);}});
 const snapshots=[];
 for(const time of [0,3,7,10]){animateProcessModel(group,time);group.updateMatrixWorld(true);const state=[];group.traverse(obj=>{state.push(...obj.position.toArray(),...obj.rotation.toArray().slice(0,3),...obj.scale.toArray(),obj.visible);if(obj.isMesh){const values=obj.geometry.attributes.position.array;assert.ok(values.every(Number.isFinite));}});snapshots.push(JSON.stringify(state));}
 assert.ok(new Set(snapshots).size>1,`Stage ${index} must perform a visible operation`);
 if(index===0){animateProcessModel(group,1);const early=group.userData.meltFraction;animateProcessModel(group,8);assert.ok(group.userData.meltFraction>early);assert.ok(group.getObjectByName('solid-scrap').scale.x<.2);}
 if(index===3){animateProcessModel(group,1);const early=group.userData.coilOuterRadius,bore=group.userData.coilBoreRadius;animateProcessModel(group,10);assert.ok(group.userData.coilOuterRadius>early*1.3);assert.equal(group.userData.coilBoreRadius,bore);}
}
const coil=createCoil(new THREE.Group(),0,0,0);let torusCount=0,spiralCount=0;coil.traverse(o=>{if(o.geometry?.type==='TorusGeometry')torusCount++;if(o.name==='continuous-winding')spiralCount++;});assert.equal(torusCount,0);assert.equal(spiralCount,2);
const html=fs.readFileSync(new URL('dist/index.html',root),'utf8');
for(const [,asset] of html.matchAll(/(?:src|href)="\.\/([^"]+)"/g)){
 if(asset==='simulator')continue; // Served navigation route, not a static asset.
 assert.ok(fs.existsSync(new URL('dist/'+asset.split('?')[0],root)),asset);
}
assert.ok(html.includes('href="./simulator"'));
assert.ok(html.includes('aria-label="Open simulation"'));
const clock=createStageClock(12);
assert.equal(clock.tick(11.9,11900).advance,false);
clock.press(11900);
const held=clock.tick(1,12900);
assert.ok(held.animationTime>12);
assert.equal(held.held,true);
assert.equal(held.advance,false);
clock.release(12900);
assert.equal(clock.tick(5,17900).advance,false);
clock.reset();
assert.equal(clock.tick(12,29900).advance,true);
clock.reset();
clock.press(30000);
clock.release(30100);
assert.equal(clock.tick(12,42100).advance,true);
for(let i=0;i<9;i++)assert.ok(fs.existsSync(new URL(`dist/assets/stage-${i}.svg`,root)));
assert.ok(fs.statSync(new URL('dist/assets/manrope.ttf',root)).size>1000);
console.log(`Passed: ${cases} independent schedule comparisons, 9 Three.js models (${meshCount} meshes), and required assets.`);
