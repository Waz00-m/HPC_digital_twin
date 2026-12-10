import * as T from './three.module.min.js';
import {warehouseCount} from './warehouse-seed.mjs';
import {indiaLand} from './india-geometry.mjs';

export const globeRadius = 30;
const radians = Math.PI / 180;

export const indiaFocus=Object.freeze({latitude:22.8,longitude:82.0});
const siteScale=.18;

function insideRing(ring,longitude,latitude) {
  let inside=false;
  for(let i=0,j=ring.length-1;i<ring.length;j=i++) {
    const [x,y]=ring[i], [prevX,prevY]=ring[j];
    if((y>latitude)!==(prevY>latitude)&&longitude<(prevX-x)*(latitude-y)/(prevY-y)+x) inside=!inside;
  }
  return inside;
}
const land=indiaLand.map(([outer,...holes])=>{
  const xs=outer.map(point=>point[0]), ys=outer.map(point=>point[1]);
  return {outer,holes,west:Math.min(...xs),east:Math.max(...xs),south:Math.min(...ys),north:Math.max(...ys)};
});
export function isIndiaLand(longitude,latitude) {
  return land.some(({outer,holes,west,east,south,north})=>
    longitude>=west&&longitude<=east&&latitude>=south&&latitude<=north&&
    insideRing(outer,longitude,latitude)&&!holes.some(ring=>insideRing(ring,longitude,latitude)));
}

function direction(latitude,longitude) {
  const lat=latitude*radians, lon=longitude*radians;
  return new T.Vector3(Math.cos(lat)*Math.sin(lon),Math.sin(lat),Math.cos(lat)*Math.cos(lon));
}
function elevation(latitude,longitude) {
  const highlands=T.MathUtils.smoothstep(latitude,24,36);
  return .085 + highlands*.20*(.46+.43*Math.sin(longitude*.62+latitude*.58)**2);
}
function groundPoint(point,offset=0) {
  const [longitude,latitude]=point;
  return direction(latitude,longitude).multiplyScalar(globeRadius+elevation(latitude,longitude)+offset);
}

const moss=new T.Color(0x407164), leaf=new T.Color(0x70905d), ridge=new T.Color(0xa48b64);
function mapGrid() {
  const positions=[];
  function line(start,end,resolution) {
    let previous=direction(start[0],start[1]).multiplyScalar(globeRadius-.025);
    for(let j=1;j<=resolution;j++) {
      const t=j/resolution;
      const next=direction(T.MathUtils.lerp(start[0],end[0],t),T.MathUtils.lerp(start[1],end[1],t))
        .multiplyScalar(globeRadius-.025);
      positions.push(previous,next);
      previous=next;
    }
  }
  for(let latitude=-5;latitude<=50;latitude+=5) line([latitude,51],[latitude,113],62);
  for(let longitude=55;longitude<=110;longitude+=5) line([-8,longitude],[52,longitude],60);
  return new T.LineSegments(new T.BufferGeometry().setFromPoints(positions),
    new T.LineBasicMaterial({color:0x597f95,transparent:true,opacity:.24}));
}

function makeTerrain(group) {
  const coordinates=[], shades=[];
  const color=new T.Color();
  const edgeLimit=1.05**2;
  function triangle(a,b,c) {
    const edges=[[a,b,c],[b,c,a],[c,a,b]];
    const lengths=edges.map(([p,q])=>p.distanceToSquared(q));
    const longest=lengths.indexOf(Math.max(...lengths));
    if(lengths[longest]>edgeLimit) {
      const [p,q,r]=edges[longest];
      const middle=p.clone().lerp(q,.5);
      triangle(p,middle,r);
      triangle(middle,q,r);
      return;
    }
    const longitude=(a.x+b.x+c.x)/3, latitude=(a.y+b.y+c.y)/3;
    const fleck=.52+.28*Math.sin(latitude*.79+longitude*.48)*Math.cos(longitude*.91-latitude*.42);
    color.copy(moss).lerp(leaf,fleck).lerp(ridge,T.MathUtils.smoothstep(latitude,25,37)*.66);
    const points=[a,b,c].map(p=>groundPoint([p.x,p.y]));
    for(const point of points) {
      coordinates.push(point.x,point.y,point.z);
      shades.push(color.r,color.g,color.b);
    }
  }

  const rimMaterial=new T.LineBasicMaterial({color:0xb0c58b,transparent:true,opacity:.76});
  for(const {outer,holes} of land) {
    const rings=[outer,...holes];
    const projected=rings.map(ring=>ring.map(([x,y])=>new T.Vector2(x,y)));
    const [shape,...cutouts]=projected;
    const points=projected.flat();
    for(const [a,b,c] of T.ShapeUtils.triangulateShape(shape,cutouts)) triangle(points[a],points[b],points[c]);
    for(const ring of rings) {
      const positions=[];
      ring.forEach((point,i)=>{
        const next=ring[(i+1)%ring.length];
        const segments=Math.max(1,Math.ceil(Math.hypot(next[0]-point[0],next[1]-point[1])/.48));
        for(let step=0;step<segments;step++) {
          positions.push(groundPoint([T.MathUtils.lerp(point[0],next[0],step/segments),
            T.MathUtils.lerp(point[1],next[1],step/segments)],.014));
        }
      });
      group.add(new T.LineLoop(new T.BufferGeometry().setFromPoints(positions),rimMaterial));
    }
  }
  const geometry=new T.BufferGeometry();
  geometry.setAttribute('position',new T.Float32BufferAttribute(coordinates,3));
  geometry.setAttribute('color',new T.Float32BufferAttribute(shades,3));
  return new T.Mesh(geometry,new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide}));
}

function hash(value) {
  const raw=Math.sin(value*78.233+19.1)*43758.5453123;
  return raw-Math.floor(raw);
}
function site(latitude,longitude) {
  return {latitude,longitude,unit:direction(latitude,longitude)};
}
let siteCatalog;
function buildSites() {
  const candidates=[];
  for(let row=0;row<112;row++) {
    const latitude=8.2+row*.26;
    for(let column=0;column<114;column++) {
      const longitude=68+column*.26+(row%2)*.13;
      if(isIndiaLand(longitude,latitude)&&isIndiaLand(longitude-.32,latitude)&&
          isIndiaLand(longitude+.32,latitude)&&isIndiaLand(longitude,latitude-.32)&&isIndiaLand(longitude,latitude+.32)) {
        candidates.push(site(latitude,longitude));
      }
    }
  }
  // The source marker is near Bengaluru. Farthest-point selection keeps every prefix well spread.
  const hub=site(12.9716,77.5946);
  const sites=[hub];
  const gaps=candidates.map(candidate=>candidate.unit.distanceToSquared(hub.unit));
  while(sites.length<warehouseCount) {
    let best=0;
    for(let i=1;i<gaps.length;i++) if(gaps[i]>gaps[best]) best=i;
    const selected=candidates.splice(best,1)[0];
    gaps.splice(best,1);
    sites.push(selected);
    candidates.forEach((candidate,i)=>{gaps[i]=Math.min(gaps[i],candidate.unit.distanceToSquared(selected.unit));});
  }
  return sites.map((point,index)=>({...point,number:index+1,angle:hash(index+1)*Math.PI*2}));
}
export function globeWarehouses(limit=warehouseCount) {
  if(!Number.isInteger(limit)||limit<1||limit>warehouseCount) throw new RangeError('Choose 1–150 warehouses.');
  siteCatalog??=buildSites();
  return siteCatalog.slice(0,limit).map(point=>({...point,unit:point.unit.clone()}));
}

function gableGeometry() {
  const shape=new T.Shape();
  shape.moveTo(-.5,0);
  shape.lineTo(.5,0);
  shape.lineTo(0,.5);
  shape.closePath();
  const geometry=new T.ExtrudeGeometry(shape,{depth:1,bevelEnabled:false});
  geometry.translate(0,0,-.5);
  return geometry;
}

export function createIndustrialGlobe(limit=warehouseCount) {
  const group=new T.Group();
  const ocean=new T.Mesh(new T.SphereGeometry(globeRadius-.09,100,68),new T.MeshBasicMaterial({color:0x172e40}));
  const occluder=makeTerrain(group);
  group.add(ocean,mapGrid(),occluder);

  const sites=globeWarehouses(limit);
  const box=new T.BoxGeometry(1,1,1);
  const gable=gableGeometry();
  const material=new T.MeshPhongMaterial({shininess:17,specular:0x202027});
  const tint=new T.Color();
  const dummy=new T.Object3D();
  const up=new T.Vector3(0,1,0);
  const top=new T.Vector3();
  const yaw=new T.Quaternion();
  function buildings(geometry,options) {
    const mesh=new T.InstancedMesh(geometry,material,sites.length);
    sites.forEach((site,index)=>{
      const {unit,angle,latitude,longitude}=site;
      const radial=globeRadius+elevation(latitude,longitude);
      const [x,y,z,w,h,d]=options.frame;
      dummy.quaternion.setFromUnitVectors(up,unit).multiply(yaw.setFromAxisAngle(up,angle));
      dummy.position.set(x*siteScale,y*siteScale,z*siteScale).applyQuaternion(dummy.quaternion).addScaledVector(unit,radial);
      dummy.scale.set(w*siteScale,h*siteScale,d*siteScale);
      dummy.updateMatrix();
      mesh.setMatrixAt(index,dummy.matrix);
      mesh.setColorAt(index,tint.setHex(options.color));
      if (options.marker) site.marker=top.copy(unit).multiplyScalar(radial+1.46*siteScale).clone();
    });
    group.add(mesh);
    return mesh;
  }
  const pads=buildings(box,{frame:[0,.015,0,2.45,.18,1.93],color:0x758473});
  const walls=buildings(box,{frame:[0,.49,0,1.96,.91,1.53],color:0xd2d6cf});
  const roof=buildings(gable,{frame:[0,.94,0,2.14,.75,1.68],color:0x55728d,marker:true});
  buildings(box,{frame:[0,.38,.773,1.04,.64,.055],color:0x426476});
  const light=new T.Mesh(new T.SphereGeometry(.042,10,6),new T.MeshBasicMaterial({color:0x87ffe6}));
  light.position.copy(sites[0].marker).addScaledVector(sites[0].unit,.015);
  group.add(light);
  const brackets=[];
  for(const x of [-1,1]) for(const y of [-1,1]) {
    const corner=new T.Shape();
    corner.moveTo(x*1.61,y*1.61);
    corner.lineTo(x*1.61,y*1.01);
    corner.lineTo(x*1.50,y*1.01);
    corner.lineTo(x*1.50,y*1.50);
    corner.lineTo(x*1.01,y*1.50);
    corner.lineTo(x*1.01,y*1.61);
    corner.closePath();
    brackets.push(corner);
  }
  const highlight=new T.Mesh(new T.ShapeGeometry(brackets),new T.MeshBasicMaterial({side:T.DoubleSide}));
  const front=new T.Vector3(0,0,1);
  highlight.scale.setScalar(siteScale);
  highlight.visible=false;
  group.add(highlight);

  return {
    group,occluder,warehouseCount:sites.length,pickMeshes:[walls,roof,pads],
    warehouseForHit(hit) {return sites[hit.instanceId]?.number;},
    marker(number) {return sites[number-1]?.marker.clone();},
    entryYaw(number) {
      const {unit,angle}=sites[number-1];
      const east=new T.Vector3().crossVectors(up,unit).normalize();
      const north=new T.Vector3().crossVectors(unit,east);
      const facade=front.clone().applyAxisAngle(up,angle)
        .applyQuaternion(new T.Quaternion().setFromUnitVectors(up,unit));
      return Math.atan2(-facade.dot(east),-facade.dot(north));
    },
    setHighlight(number,color) {
      const site=sites[number-1];
      highlight.visible=Boolean(site);
      if(!site) return;
      highlight.material.color.setHex(color);
      highlight.position.copy(site.marker).addScaledVector(site.unit,-1.12*siteScale);
      highlight.quaternion.setFromUnitVectors(front,site.unit);
    },
    dispose() {
      const geometries=new Set(),materials=new Set();
      group.traverse(part=>{
        if(part.isInstancedMesh) part.dispose();
        if(part.geometry) geometries.add(part.geometry);
        if(part.material) materials.add(part.material);
      });
      for(const geometry of geometries) geometry.dispose();
      for(const item of materials) item.dispose();
      group.clear();
    },
  };
}
