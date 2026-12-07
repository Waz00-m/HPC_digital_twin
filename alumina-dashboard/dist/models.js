import * as T from './assets/three.module.min.js';

// Schematic teaching models. Geometry and cycle timing are illustrative; these
// animations are not thermodynamic, rolling-force or machine-control solvers.
const material = (color,metalness=.55,roughness=.35,extra={}) => new T.MeshStandardMaterial({color,metalness,roughness,...extra});
export const materials = {
  metal:material('#aab9c4',.82,.3), edge:material('#e1e8e9',.7,.32),
  frame:material('#285993',.48,.36), dark:material('#273c47',.45,.4),
  base:material('#455b63',.45,.48), belt:material('#182a33',.2,.6),
  hot:material('#c5b6a1',.65,.4,{emissive:'#a34d18',emissiveIntensity:.16}),
  lining:material('#a78060',.12,.8), pool:material('#c2c8c5',.78,.2,{emissive:'#bd5f25',emissiveIntensity:.2}),
  signal:material('#76c9ba',.2,.3,{emissive:'#248a78',emissiveIntensity:.4}),
  copper:material('#c18746',.5,.4), black:material('#17242b',.2,.55)
};
const M=materials;
export function box(g,x,y,z,w,h,d,m=M.metal,name='') {
  const mesh=new T.Mesh(new T.BoxGeometry(w,h,d),m);mesh.position.set(x,y,z);mesh.name=name;g.add(mesh);return mesh;
}
function cylinder(g,x,y,z,r,h,m=M.metal,axis='z',name='') {
  const geo=new T.CylinderGeometry(r,r,h,40);
  if(axis==='z')geo.rotateX(Math.PI/2);if(axis==='x')geo.rotateZ(Math.PI/2);
  const mesh=new T.Mesh(geo,m);mesh.position.set(x,y,z);mesh.name=name;g.add(mesh);
  if(axis==='z'&&['work-roll','edge-trimmer'].includes(name))box(mesh,r*.55,0,h/2+.012,r*.35,.045,.015,M.dark);
  return mesh;
}
function platform(g,w=7,d=4.5){box(g,0,-.25,0,w,.35,d,M.base);box(g,0,-.055,0,w-.1,.04,d-.1,M.edge);}
function conveyor(g,x,length=6,y=.75,width=1.6){
  box(g,x,y-.28,0,length,.22,width+.24,M.dark);
  const rollers=[];
  for(let xx=x-length/2+.16;xx<x+length/2;xx+=.38)rollers.push(cylinder(g,xx,y-.1,0,.11,width,M.metal));
  for(const z of [-width/2-.1,width/2+.1])box(g,x,y-.06,z,length,.11,.07,M.frame);
  for(const xx of [x-length/2+.5,x+length/2-.5])for(const z of [-.7,.7])box(g,xx,.25,z,.12,.6,.12,M.dark);
  return rollers;
}
function cabinet(g,x,z){box(g,x,.65,z,.55,1.3,.5,M.frame);box(g,x,.87,z+.26,.39,.4,.02,M.black);box(g,x,.9,z+.28,.3,.16,.01,M.signal);}

export function createCoil(parent,x,y,z,r=1.1,width=1.35) {
  const coil=new T.Group();coil.name='wound-strip-coil';coil.position.set(x,y,z);
  const outer=new T.CylinderGeometry(r,r,width,80,1,true);outer.rotateX(Math.PI/2);
  const shell=new T.Mesh(outer,M.metal);shell.name='coil-outer-shell';coil.add(shell);
  const inner=new T.CylinderGeometry(r*.36,r*.36,width,64,1,true);inner.rotateX(Math.PI/2);
  const bore=new T.Mesh(inner,new T.MeshStandardMaterial({color:'#73848e',metalness:.75,roughness:.4,side:T.DoubleSide}));bore.name='coil-fixed-bore';coil.add(bore);
  const endMaterial=new T.MeshStandardMaterial({color:'#bdc8cd',metalness:.73,roughness:.35,side:T.DoubleSide});
  const faces=[],windings=[];
  for(const side of [-1,1]){
    const face=new T.Mesh(new T.RingGeometry(r*.36,r,80),endMaterial);face.position.z=side*width/2;coil.add(face);faces.push(face);
    // One continuous Archimedean spiral at each cut face: winding layers,
    // rather than separate rounded torus rings along the strip width.
    const points=[];const turns=12;
    for(let i=0;i<=turns*70;i++){const u=i/(turns*70),a=u*turns*Math.PI*2,rr=r*(.365+.63*u);points.push(new T.Vector3(Math.cos(a)*rr,Math.sin(a)*rr,side*(width/2+.02)));}
    const line=new T.Line(new T.BufferGeometry().setFromPoints(points),new T.LineBasicMaterial({color:'#344a56',transparent:true,opacity:.95}));line.name='continuous-winding';coil.add(line);windings.push(line);
  }
  const tail=box(coil,r*.8,0,0,r*.4,.025,width,M.edge,'strip-tail');
  coil.userData.setOuterRadius=radius=>{
    radius=Math.max(r*.4,Math.min(r,radius));shell.scale.set(radius/r,radius/r,1);tail.position.x=radius*.8;tail.scale.x=radius/r;
    for(const face of faces){const a=face.geometry.attributes.position;for(let j=81;j<a.count;j++){const angle=(j-81)/80*Math.PI*2;a.setXY(j,Math.cos(angle)*radius,Math.sin(angle)*radius);}a.needsUpdate=true;}
    for(const line of windings){const a=line.geometry.attributes.position;for(let j=0;j<a.count;j++){const u=j/(a.count-1),angle=u*12*Math.PI*2,rr=r*.365+(radius-r*.37)*u;a.setXY(j,Math.cos(angle)*rr,Math.sin(angle)*rr);}a.needsUpdate=true;}
    coil.userData.outerRadius=radius;coil.userData.boreRadius=r*.36;
  };
  parent.add(coil);return coil;
}
function flowMarks(g,y,hot=false,start=-3.2,end=3.6){
  const marks=[];for(let i=0;i<9;i++)marks.push(box(g,0,y+.055,0,.025,.012,1.27,hot?M.copper:M.frame,'strip-tracking-mark'));
  return t=>marks.forEach((m,i)=>{m.position.x=start+((i*(end-start)/9+t*1.12)%(end-start));});
}
function mill(g,{final=false,hot=false,feedback=false}={}) {
  platform(g,7.6,4.5);const rolls=[];const idlers=conveyor(g,0,7,1.3,1.55);
  const upper=new T.Group();upper.name='roll-gap-actuator';g.add(upper);
  for(const z of [-1.1,1.1]){
    for(const x of [-.55,.55])box(g,x,1.65,z,.2,2.85,.32,M.frame);
    box(g,0,3.08,z,1.5,.25,.5,M.edge);box(g,0,.3,z,1.5,.24,.5,M.dark);
    cylinder(g,0,3.4,z,.14,.45,M.dark,'y');
  }
  for(const [target,y,r] of [[g,.72,.38],[g,1.22,.25],[upper,1.82,.25],[upper,2.32,.38]])rolls.push(cylinder(target,0,y,0,r,2.4,M.metal,'z','work-roll'));
  box(g,-1.9,1.52,0,3.4,hot?.13:final?.065:.095,1.4,hot?M.hot:M.metal,'incoming-strip');
  box(g,1.9,1.52,0,3.4,hot?.065:final?.025:.045,1.4,hot?M.hot:M.edge,'outgoing-strip');
  box(g,0,1.52,0,.6,.06,1.4,hot?M.hot:M.edge);
  cabinet(g,-2.8,1.7);box(g,1.1,.55,-1.65,.75,.8,.5,M.dark);cylinder(g,1.1,1.1,-1.65,.2,.35,M.frame,'y');
  const updateMarks=flowMarks(g,1.54,hot);
  const sensor=new T.Group();sensor.name='gauge-scanner';sensor.position.x=2;g.add(sensor);
  if(feedback){
    for(const z of [-.95,.95])box(sensor,0,1.9,z,.15,1.8,.16,M.dark);
    box(sensor,0,2.8,0,.2,.15,2.1,M.edge);
    box(sensor,0,1.85,0,.035,.6,1.42,new T.MeshBasicMaterial({color:'#53a998',transparent:true,opacity:.2,depthWrite:false}),'measurement-beam');
  }
  return (t,p)=>{
    rolls.forEach((roll,i)=>roll.rotation.z=t*(i<2?-2.2:2.2));idlers.forEach(roll=>roll.rotation.z=-t*3);
    updateMarks(t);upper.position.y=feedback?.045*Math.sin(t*1.5)*(.15+.85*(1-p)):.005*Math.sin(t*2);
    sensor.position.z=feedback?Math.sin(t*1.3)*.12:0;
    g.userData.measurement=feedback?{gaugeError:.08*Math.sin(t*1.5)*(1-p),correction:upper.position.y}:null;
  };
}

export const cycleDuration=12;
export const phases=[
  ['Charge solid scrap','Heat and melt','Circulate liquid metal','Tap into casting route'],
  ['Feed the slab','Mill the surface','Saw to length','Separate the cut stock'],
  ['Feed heated stock','Reduce the section','Extend the strip','Deliver rolled strip'],
  ['Feed strip to mandrel','Wind under tension','Build the coil','Complete the winding'],
  ['Unwind the feed','Guide the strip','Maintain tension','Deliver stable feed'],
  ['Feed the strip','Reduce the gauge','Maintain strip tension','Deliver thinner strip'],
  ['Measure thickness and shape','Compare with setpoints','Adjust mill actuators','Reduce the deviation'],
  ['Feed reduced strip','Apply a finishing pass','Control the exit gauge','Deliver final strip'],
  ['Inspect the surface','Trim the strip edges','Rewind finished material','Apply securing bands']
];
export function phaseAt(index,time){return phases[index][Math.min(3,Math.floor(((time%cycleDuration)/cycleDuration)*4))];}
export function animateProcessModel(group,time){
  const phase=(time%cycleDuration)/cycleDuration;
  group.userData.animate(time,phase);group.userData.cycle=phase;group.userData.phase=phaseAt(group.userData.index,time);
}
export function createProcessModel(index){
  const g=new T.Group();g.userData.index=index;let animate=()=>{};
  if(index===0){
    platform(g,7.5,5);box(g,-.55,.56,0,3.7,1.1,3,M.frame);
    box(g,-.55,1.16,0,3.65,.16,2.98,M.lining);
    // Open cutaway vessel: low front wall keeps the melt and remaining scrap visible.
    for(const z of [-1.35,1.35])box(g,-.55,1.46,z,3.7,z>0?.36:.7,.25,M.lining);
    for(const x of [-2.3,1.2])box(g,x,1.46,0,.25,.7,2.7,M.lining);
    const poolGeo=new T.PlaneGeometry(3.1,2.35,36,28);poolGeo.rotateX(-Math.PI/2);
    const pool=new T.Mesh(poolGeo,M.pool);pool.name='circulating-melt-pool';pool.position.set(-.55,1.34,0);g.add(pool);
    const streaks=[];
    for(let k=0;k<6;k++){
      const vertices=new Float32Array(45*3),geometry=new T.BufferGeometry();geometry.setAttribute('position',new T.BufferAttribute(vertices,3));
      const line=new T.Line(geometry,new T.LineBasicMaterial({color:k%2?'#e7e2cf':'#7c8c89',transparent:true,opacity:.5}));line.name='liquid-circulation-streak';g.add(line);streaks.push(line);
    }
    const scraps=[];
    for(let i=0;i<12;i++){const x=-1.7+(i%4)*.77,z=-.74+Math.floor(i/4)*.72;const s=box(g,x,1.67+(i%3)*.1,z,.48,.25+(i%2)*.12,.42,i%2?M.metal:M.edge,'solid-scrap');s.rotation.set(i*.17,i*.7,i*.19);s.userData.start=s.position.clone();scraps.push(s);}
    box(g,1.64,1.15,0,1.2,.2,.6,M.lining);const stream=box(g,1.65,1.3,0,1.2,.075,.32,M.pool,'tapping-stream');
    const cast=box(g,2.5,.62,0,1.2,.55,1.25,M.dark);box(g,2.5,.94,0,1,.035,1.05,M.pool);
    cylinder(g,-2.3,2.65,-1.75,.15,3.4,M.dark,'y');cabinet(g,-2.7,1.75);
    animate=(t,p)=>{
      const melted=Math.min(1,Math.max(0,(p-.12)/.68));
      scraps.forEach((s,i)=>{const amount=Math.min(1,Math.max(0,melted*1.3-i*.025));s.scale.setScalar(Math.max(.001,1-amount));s.position.y=s.userData.start.y-amount*.38;s.rotation.y=i*.7+amount*.3;s.visible=amount<.985;});
      pool.position.y=1.32+melted*.12;const a=pool.geometry.attributes.position;
      for(let i=0;i<a.count;i++){const x=a.getX(i),z=a.getZ(i);a.setY(i,Math.sin(x*4+t*2.6)*Math.cos(z*3-t*1.8)*.032+Math.sin(z*7+t*3)*.009);}
      a.needsUpdate=true;pool.geometry.computeVertexNormals();stream.visible=p>.8;stream.scale.x=p>.8?.85+.15*Math.sin(t*7):1;
      streaks.forEach((line,k)=>{const positions=line.geometry.attributes.position,angle=t*.65+k*1.05,radius=.3+k*.11;for(let j=0;j<positions.count;j++){const theta=angle+j/positions.count*2.4;positions.setXYZ(j,-.55+Math.cos(theta)*radius*1.5,pool.position.y+.012+Math.sin(theta*2+t*2)*.018,Math.sin(theta)*radius);}positions.needsUpdate=true;line.geometry.computeBoundingSphere();});
      g.userData.meltFraction=melted;
    };
  }else if(index===1){
    platform(g,7.8,4.7);const idlers=conveyor(g,0,7, .8,1.65);
    const slab=box(g,-1.4,1.04,0,3.4,.27,1.4,M.metal,'slab-feed');
    for(const z of [-1.15,1.15])box(g,-.65,1.6,z,.26,2.9,.3,M.frame);
    box(g,-.65,3,0,.45,.3,2.8,M.frame);
    const head=new T.Group();head.name='milling-head';head.position.set(-.65,1.4,0);g.add(head);
    cylinder(head,0,.68,0,.2,1.7,M.dark,'y');const cutter=cylinder(head,0,-.2,0,.42,.17,M.edge,'y','rotating-cutter');
    for(let i=0;i<10;i++){const a=i/10*Math.PI*2;box(cutter,Math.cos(a)*.37,0,Math.sin(a)*.37,.06,.2,.06,M.copper);}
    const saw=cylinder(g,1.7,2,0,.78,.045,M.edge,'x','saw-blade');
    for(let i=0;i<32;i++){const a=i/32*Math.PI*2;const tooth=box(saw,0,Math.cos(a)*.8,Math.sin(a)*.8,.06,.09,.09,M.metal);tooth.rotation.x=a;}
    box(g,1.7,2,-1.1,.28,2.5,.3,M.frame);box(g,1.7,3.1,-.5,.3,.2,1.4,M.frame);
    const cutoff=box(g,2.1,1.04,0,.8,.27,1.4,M.metal,'cut-off-stock');
    const chips=[];for(let i=0;i<12;i++)chips.push(box(g,0,0,0,.055,.025,.12,M.edge,'swarf'));
    box(g,-.2,.2,1.5,2,.2,.65,M.dark);cabinet(g,-3,1.6);
    animate=(t,p)=>{slab.position.x=-1.6+Math.min(p/.5,1)*1.6;head.position.z=Math.sin(t*1.4)*.5;cutter.rotation.y=t*10;saw.rotation.x=-t*7;saw.position.y=2-Math.max(0,Math.sin((p-.45)*Math.PI*2))*.65;cutoff.position.x=slab.position.x+2.1+Math.max(0,p-.72)*3;
      idlers.forEach(r=>r.rotation.z=-t*2);chips.forEach((c,i)=>{const u=(t*1.5+i/12)%1;c.position.set(-.65+Math.sin(i)*u*.5,1.2-u*.95,head.position.z+.3+u*1.2);c.visible=p<.65;c.rotation.z=t+i;});};
  }else if([2,5,6,7].includes(index))animate=mill(g,{hot:index===2,final:index===7,feedback:index===6});
  else if(index===3){
    platform(g,7.4,4.4);const rollers=conveyor(g,-.95,4.4,1.6,1.4);
    box(g,-1.9,1.65,0,2.5,.035,1.35,M.edge,'feed-strip');
    const bridge=box(g,0,1.65,0,1,.035,1.35,M.edge,'tangent-feed-strip');
    const coil=createCoil(g,1.25,2.73,0,1.08,1.35);
    for(const z of [-1,1]){box(g,1.25,1.25,z,1.3,2.5,.45,M.frame);cylinder(g,1.25,2.73,z,.23,.6,M.dark);}
    const marks=flowMarks(g,1.65,false,-3.1,-.65);cabinet(g,-2.6,1.65);
    animate=(t,p)=>{
      const radius=1.08*(.65+.35*p);coil.userData.setOuterRadius(radius);coil.rotation.z=t*1.3;
      // Tangent from the last guide point to the growing coil; the mandrel
      // and bore stay fixed while outer winding layers accumulate.
      const vx=-1.9,vy=-1.08,d2=vx*vx+vy*vy,k=radius*Math.sqrt(d2-radius*radius)/d2;
      const tx=1.25+radius*radius/d2*vx+k*(-vy),ty=2.73+radius*radius/d2*vy+k*vx;
      const dx=tx+.65,dy=ty-1.65;bridge.position.set((tx-.65)/2,(ty+1.65)/2,0);bridge.scale.x=Math.hypot(dx,dy);bridge.rotation.z=Math.atan2(dy,dx);
      rollers.forEach(r=>r.rotation.z=-t*2);marks(t);g.userData.coilOuterRadius=radius;g.userData.coilBoreRadius=coil.userData.boreRadius;
    };
  }else if(index===4){
    platform(g,7.8,4.4);const coil=createCoil(g,-2.4,1.3,0,.9,1.35);
    for(const z of [-.9,.9])box(g,-2.4,.35,z,1.1,.65,.3,M.frame);
    const idlers=conveyor(g,.9,4.8,1.55,1.55);box(g,1.25,1.59,0,3.8,.035,1.35,M.edge,'guided-strip');
    const bridge=box(g,-1.525,1.895,0,1.854,.035,1.35,M.edge,'unwinding-strip');bridge.rotation.z=Math.atan2(-.61,1.75);
    const dancer=cylinder(g,.1,1.43,0,.2,1.65,M.metal,'z','tension-idler');
    const guide1=box(g,1.5,1.73,-.78,.45,.3,.14,M.frame),guide2=box(g,1.5,1.73,.78,.45,.3,.14,M.frame);
    const marks=flowMarks(g,1.59,false,-.6,3.1);cabinet(g,2.8,1.6);
    animate=(t,p)=>{coil.rotation.z=t;idlers.forEach(r=>r.rotation.z=-t*3);dancer.position.y=1.42+.08*Math.sin(t);dancer.rotation.z=-t*2;guide1.position.z=-.78+.025*Math.sin(t);guide2.position.z=.78+.025*Math.sin(t);marks(t);};
  }else{
    platform(g,7.8,4.6);const rollers=conveyor(g,-.8,5.4,1.65,1.5);box(g,-.9,1.7,0,5.6,.028,1.35,M.edge,'finished-strip');
    for(const z of [-.78,.78])cylinder(g,-.2,1.72,z,.26,.075,M.dark,'z','edge-trimmer');
    for(const z of [-.94,.94])box(g,-1.9,2.2,z,.12,1.4,.12,M.frame);
    box(g,-1.9,2.9,0,.2,.1,2,M.frame);
    const scan=box(g,-1.9,1.95,0,.03,.44,1.4,new T.MeshBasicMaterial({color:'#73c8b8',transparent:true,opacity:.25,depthWrite:false}),'inspection-light');
    const coil=createCoil(g,2.3,2.7,0,1,1.35);
    for(const z of [-.95,.95]){box(g,2.3,1.25,z,1.4,2.5,.35,M.frame);cylinder(g,2.3,2.7,z,.18,.5,M.dark);}
    box(g,1.9,1.7,0,.8,.028,1.35,M.edge);
    const straps=[];for(const z of [-.42,.42]){const strap=new T.Mesh(new T.CylinderGeometry(1.018,1.018,.06,72,1,true),M.dark);strap.geometry.rotateX(Math.PI/2);strap.position.set(2.3,2.7,z);strap.name='securing-band';g.add(strap);straps.push(strap);}
    const marks=flowMarks(g,1.71,false,-3.2,2.25);cabinet(g,-3,1.7);
    animate=(t,p)=>{const feedTime=p<.75?t:Math.floor(t/12)*12+9;rollers.forEach(r=>r.rotation.z=-feedTime*2);g.traverse(o=>{if(o.name==='edge-trimmer')o.rotation.z=feedTime*3;});coil.rotation.z=feedTime;straps.forEach((s,i)=>{s.visible=p>.72+i*.09;s.scale.set(p>.72+i*.09?1+Math.max(0,.87+i*.06-p)*1.5:1,p>.72+i*.09?1+Math.max(0,.87+i*.06-p)*1.5:1,1);});scan.position.z=Math.sin(feedTime*1.6)*.1;marks(feedTime);};
  }
  g.userData.animate=animate;animateProcessModel(g,0);return g;
}
