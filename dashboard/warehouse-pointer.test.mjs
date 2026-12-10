import assert from 'node:assert/strict';
import {test} from 'node:test';
import {bindWarehouseInput} from './public/warehouse-scene.mjs';

class Canvas extends EventTarget {
  captured=new Set();

  setPointerCapture(id) {this.captured.add(id);}
  hasPointerCapture(id) {return this.captured.has(id);}
  releasePointerCapture(id) {this.captured.delete(id);}

  pointer(type,id,x,y,{pointerType='touch',isPrimary=id===1,button=(type==='pointermove'?-1:0)}={}) {
    const event=new Event(type,{cancelable:true});
    Object.assign(event,{pointerId:id,clientX:x,clientY:y,pointerType,isPrimary,button,
      buttons:type==='pointerdown'||type==='pointermove'?1:0});
    if(type==='lostpointercapture') this.releasePointerCapture(id);
    this.dispatchEvent(event);
    if(type==='pointerup'||type==='pointercancel') this.releasePointerCapture(id);
  }

  wheel(deltaY) {
    const event=new Event('wheel',{cancelable:true});
    Object.assign(event,{deltaY,deltaMode:0});
    this.dispatchEvent(event);
    return event.defaultPrevented;
  }
}

function setup({canZoom=false}={}) {
  const canvas=new Canvas();
  const hits=[], moves=[], factors=[];
  const reset=bindWarehouseInput(canvas,{
    isEnabled:()=>true,
    canZoom:()=>canZoom,
    select:(x,y)=>hits.push([x,y]),
    orbit:(dx,dy)=>moves.push([dx,dy]),
    zoom:factor=>factors.push(factor),
  });
  return {canvas,hits,moves,factors,reset};
}

test('one finger selects with a tap and orbits incrementally with a drag',()=>{
  const {canvas,hits,moves}=setup();
  canvas.pointer('pointerdown',1,30,40);
  assert.ok(canvas.hasPointerCapture(1));
  canvas.pointer('pointerup',1,30,40);
  assert.deepEqual(hits,[[30,40]]);

  canvas.pointer('pointerdown',1,20,30);
  canvas.pointer('pointermove',1,55,50);
  canvas.pointer('pointermove',1,62,59);
  canvas.pointer('pointerup',1,62,59);
  assert.equal(moves.length,2);
  assert.deepEqual(moves.at(-1),[7,9]);
  assert.deepEqual(hits,[[30,40]]);
});

test('warehouse pinches zoom without selecting or rotating a bin',()=>{
  const {canvas,hits,moves,factors}=setup({canZoom:true});
  canvas.pointer('pointerdown',1,100,100);
  canvas.pointer('pointerdown',2,150,100);
  assert.ok(canvas.hasPointerCapture(2));
  canvas.pointer('pointermove',2,200,100);
  assert.deepEqual(factors,[.5]);
  canvas.pointer('pointermove',2,150,100);
  assert.deepEqual(factors,[.5,2]);
  canvas.pointer('pointerup',2,150,100);
  canvas.pointer('pointerup',1,100,100);
  assert.deepEqual(moves,[]);
  assert.deepEqual(hits,[]);
  canvas.pointer('pointerdown',1,140,150);
  canvas.pointer('pointerup',1,140,150);
  assert.deepEqual(hits,[[140,150]]);
});

test('neither a pinch nor a mouse wheel zooms the globe',()=>{
  const {canvas,hits,factors}=setup();
  canvas.pointer('pointerdown',1,100,100);
  canvas.pointer('pointerdown',2,150,100);
  canvas.pointer('pointermove',2,200,100);
  canvas.pointer('pointerup',2,200,100);
  canvas.pointer('pointerup',1,100,100);
  assert.equal(canvas.wheel(-100),false);
  assert.deepEqual(factors,[]);
  assert.deepEqual(hits,[]);
});

test('a cancelled or interrupted gesture never selects',()=>{
  const {canvas,hits,reset}=setup();
  canvas.pointer('pointerdown',1,10,20);
  canvas.pointer('pointercancel',1,10,20);
  canvas.pointer('pointerup',1,10,20);
  canvas.pointer('pointerdown',1,30,40);
  canvas.pointer('lostpointercapture',1,30,40);
  canvas.pointer('pointerup',1,30,40);
  canvas.pointer('pointerdown',1,50,60);
  reset();
  canvas.pointer('pointerup',1,50,60);
  assert.deepEqual(hits,[]);
  assert.equal(canvas.hasPointerCapture(1),false);
});

test('mouse fallback selects, orbits and scrolls inside the warehouse',()=>{
  const {canvas,hits,moves,factors}=setup({canZoom:true});
  const mouse={pointerType:'mouse'};
  canvas.pointer('pointerdown',1,10,20,{...mouse,button:2});
  canvas.pointer('pointerup',1,10,20,{...mouse,button:2});
  assert.deepEqual(hits,[]);

  canvas.pointer('pointerdown',1,10,20,mouse);
  canvas.pointer('pointerup',1,10,20,mouse);
  canvas.pointer('pointerdown',1,50,60,mouse);
  canvas.pointer('pointermove',1,70,80,mouse);
  canvas.pointer('pointerup',1,70,80,mouse);
  assert.deepEqual(hits,[[10,20]]);
  assert.deepEqual(moves,[[20,20]]);
  assert.equal(canvas.wheel(-100),true);
  assert.ok(factors[0]>0&&factors[0]<1);
});
