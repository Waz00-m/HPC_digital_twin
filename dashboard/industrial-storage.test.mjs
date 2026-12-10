import assert from 'node:assert/strict';
import {test} from 'node:test';
import * as T from './public/three.module.min.js';
import {buildIndustrialBins,createIndustrialBinAssets} from './public/industrial-bin-models.mjs';
import {industrialBinDimensions,industrialLayout} from './public/industrial-layout.mjs';
import {demoConfiguration,projectBins,warehouseCount} from './public/warehouse-seed.mjs';

const source=demoConfiguration().bins.map(bin=>({...bin,id:bin.binId,hasReading:false}));

test('capacity determines the bin shape and increases its size within each model',()=>{
  const bands=[[5,59],[60,224],[225,599],[600,1599],[1600,3000]];
  const models=new Set();
  for(const [minimum,maximum] of bands) {
    const small=industrialBinDimensions(minimum), large=industrialBinDimensions(maximum);
    assert.equal(large.model,small.model);
    models.add(small.model);
    for(const dimension of ['width','height','depth']) assert.ok(large[dimension]>small[dimension]);
  }
  assert.equal(models.size,5);
});

test('each warehouse has five bin models and clearance between non-stacked bins',()=>{
  for(let number=1;number<=warehouseCount;number++) {
    const {positions}=industrialLayout(projectBins(source,number),number);
    assert.equal(new Set(positions.map(bin=>bin.model)).size,5);
    const extents=positions.map(bin=>({
      ...bin,
      halfX:(bin.width*Math.abs(Math.cos(bin.angle))+bin.depth*Math.abs(Math.sin(bin.angle)))/2,
      halfZ:(bin.width*Math.abs(Math.sin(bin.angle))+bin.depth*Math.abs(Math.cos(bin.angle)))/2,
    }));
    extents.forEach((bin,index)=>{
      for(const next of extents.slice(index+1)) {
        if(bin.y+bin.height<=next.y || next.y+next.height<=bin.y) continue;
        const gapX=Math.abs(bin.x-next.x)-bin.halfX-next.halfX;
        const gapZ=Math.abs(bin.z-next.z)-bin.halfZ-next.halfZ;
        assert.ok(Math.max(gapX,gapZ)>.3);
      }
    });
  }
});

test('instanced model hits retain the original bin index',()=>{
  const {positions}=industrialLayout(source,1);
  const baseMaterial=new T.MeshStandardMaterial();
  const assets=createIndustrialBinAssets(baseMaterial);
  const box=new T.BoxGeometry();
  const transform=new T.Object3D();
  function batch(parts,geometry=box,material=baseMaterial) {
    const mesh=new T.InstancedMesh(geometry,material,parts.length);
    parts.forEach(({x,y,z,width,height,depth,angle},index)=>{
      transform.position.set(x,y,z);
      transform.rotation.y=angle;
      transform.scale.set(width,height,depth);
      transform.updateMatrix();
      mesh.setMatrixAt(index,transform.matrix);
    });
    return mesh;
  }
  const {pickMeshes}=buildIndustrialBins(positions,assets,batch);
  assert.equal(pickMeshes.length,6);
  const tested=new Set(), ray=new T.Raycaster();
  positions.forEach(({x,y,z,model},index)=>{
    if(tested.has(model)||positions.some(bin=>bin.x===x&&bin.z===z&&bin.y>y)) return;
    ray.set(new T.Vector3(x,10,z),new T.Vector3(0,-1,0));
    const hit=ray.intersectObjects(pickMeshes,false)[0];
    assert.equal(hit.object.userData.binIndices[hit.instanceId],index);
    tested.add(model);
  });
  assert.equal(tested.size,5);
});
