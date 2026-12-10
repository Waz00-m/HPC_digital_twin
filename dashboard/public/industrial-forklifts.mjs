import * as T from './three.module.min.js';

const forkReach=1.68;
const travelSpeed=3.7;
const angularSpeed=2.7;
const bed=.14, carry=.53, transfer=.81;
const turn=(a,b)=>Math.atan2(Math.sin(b-a),Math.cos(b-a));
const heading=(a,b)=>Math.atan2(b.x-a.x,b.z-a.z);
const mix=(a,b,t)=>a+(b-a)*t;

export function forkliftCycle(route) {
  const {points,pickupIndex,dropIndex,pickupHeading,dropHeading}=route;
  const phases=[];
  let duration=0, yaw=heading(points.at(-1),points[0]);
  let loaded=false;
  const add=(phase,seconds,from,to,a,b,liftA,liftB)=>{
    if(seconds<=0) return;
    phases.push({phase,start:duration,end:duration+seconds,from,to,a,b,liftA,liftB,loaded});
    duration+=seconds;
  };
  function face(point,direction,lift) {
    const delta=turn(yaw,direction);
    add('Turning',Math.abs(delta)/angularSpeed,point,point,yaw,yaw+delta,lift,lift);
    yaw=direction;
  }
  points.forEach((point,index)=>{
    if(index===pickupIndex) {
      face(point,pickupHeading,bed);
      add('Collecting',.44,point,point,yaw,yaw,bed,bed);
      loaded=true;
      add('Lifting',1.55,point,point,yaw,yaw,bed,carry);
    }
    if(index===dropIndex) {
      face(point,dropHeading,carry);
      add('Raising to bin',.67,point,point,yaw,yaw,carry,transfer);
      add('Depositing',1.65,point,point,yaw,yaw,transfer,transfer);
      loaded=false;
      add('Lowering',1.05,point,point,yaw,yaw,transfer,bed);
    }
    const next=points[(index+1)%points.length], lift=loaded?carry:bed;
    face(point,heading(point,next),lift);
    add(loaded?'Carrying':'Driving',Math.hypot(next.x-point.x,next.z-point.z)/travelSpeed,point,next,yaw,yaw,lift,lift);
  });
  const pickup=points[pickupIndex];
  const supply={x:pickup.x+Math.sin(pickupHeading)*forkReach,z:pickup.z+Math.cos(pickupHeading)*forkReach};
  return {
    duration,supply,
    at(seconds) {
      const time=((seconds%duration)+duration)%duration;
      const part=phases.find(item=>time<item.end)??phases[0];
      const progress=(time-part.start)/(part.end-part.start);
      return {phase:part.phase,x:mix(part.from.x,part.to.x,progress),z:mix(part.from.z,part.to.z,progress),
        yaw:mix(part.a,part.b,progress),fork:mix(part.liftA,part.liftB,progress),
        loaded:part.loaded,progress,beforePickup:time<phases.find(item=>item.phase==='Lifting').start};
    },
  };
}

export function createForklifts(routes,warehouseNumber) {
  const group=new T.Group();
  const cube=new T.BoxGeometry();
  const wheel=new T.CylinderGeometry(.26,.26,.17,12);
  wheel.rotateZ(Math.PI/2);
  const palette={
    paint:0xf8bc4d, blue:0x60bcf4, steel:0x303e4a, tire:0x192531,
    driver:0x425972, light:0xffe5a5, load:0xc29562, wood:0xa77749, beacon:0xff8547,
  };
  const materials=Object.fromEntries(Object.entries(palette).map(([name,color])=>[
    name,new T.MeshStandardMaterial({color,roughness:.73,emissive:name==='beacon'?0xbb480b:0,emissiveIntensity:.55}),
  ]));
  function block(parent,name,x,y,z,w,h,d) {
    const mesh=new T.Mesh(cube,materials[name]);
    mesh.position.set(x,y,z);
    mesh.scale.set(w,h,d);
    parent.add(mesh);
    return mesh;
  }
  function pallet(parent) {
    const load=new T.Group();
    block(load,'wood',0,.043,0,.66,.085,.69);
    block(load,'load',0,.242,0,.56,.33,.56);
    block(load,'steel',0,.251,0,.075,.34,.57);
    parent.add(load);
    return load;
  }
  const vehicles=routes.map((route,index)=>{
    const cycle=forkliftCycle(route);
    const chassis=new T.Group(), prongs=new T.Group();
    group.add(chassis);
    chassis.add(prongs);
    const paint=index===0?'paint':'blue';
    block(chassis,paint,0,.31,-.14,1.03,.39,1.42);
    block(chassis,paint,0,.56,-.62,.93,.34,.44);
    block(chassis,'driver',0,.61,-.14,.40,.27,.35);
    block(chassis,'steel',0,1.46,-.15,1.02,.11,1.05);
    block(chassis,'beacon',.28,1.59,-.48,.17,.16,.17);
    block(chassis,'steel',0,.93,.72,.76,.86,.11);
    for(const side of [-1,1]) {
      block(chassis,'steel',side*.44,.99,-.54,.078,.91,.078);
      block(chassis,'steel',side*.44,.99,.31,.078,.91,.078);
      block(chassis,'light',side*.34,.48,.57,.16,.10,.06);
      for(const z of [-.57,.40]) {
        const tire=new T.Mesh(wheel,materials.tire);
        tire.position.set(side*.51,.25,z);
        chassis.add(tire);
      }
      block(prongs,'steel',side*.23,.0,1.28,.095,.07,1.29);
    }
    block(prongs,'steel',0,.038,.68,.72,.11,.13);
    const carried=pallet(prongs), waiting=pallet(group), unloading=pallet(group);
    carried.position.z=forkReach;
    waiting.position.set(cycle.supply.x,.12,cycle.supply.z);
    return {chassis,prongs,carried,waiting,unloading,route,cycle,
      offset:((warehouseNumber-1)%7)*.75+index*5.4};
  });
  return {
    group,
    update(elapsedSeconds) {
      return vehicles.map(({chassis,prongs,carried,waiting,unloading,route,cycle,offset})=>{
        const state=cycle.at(elapsedSeconds+offset);
        chassis.position.set(state.x,0,state.z);
        chassis.rotation.y=state.yaw;
        prongs.position.y=state.fork;
        const delivering=state.phase==='Depositing', release=delivering&&state.progress>.23;
        carried.visible=state.loaded&&!release;
        waiting.visible=state.beforePickup;
        unloading.visible=release&&state.progress<.86;
        if(release) {
          const t=T.MathUtils.clamp((state.progress-.23)/.48,0,1);
          unloading.position.set(
            mix(state.x+Math.sin(state.yaw)*forkReach,route.delivery.x,t),
            mix(transfer,.24,t*t),
            mix(state.z+Math.cos(state.yaw)*forkReach,route.delivery.z,t));
          unloading.rotation.y=state.yaw;
        }
        return state.phase;
      });
    },
    dispose() {
      cube.dispose();
      wheel.dispose();
      for(const material of Object.values(materials)) material.dispose();
      group.clear();
    },
  };
}
