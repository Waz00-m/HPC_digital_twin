import * as T from './three.module.min.js';
import {createIndustrialGlobe,indiaFocus} from './industrial-globe.mjs';
import {createForklifts} from './industrial-forklifts.mjs';
import {createIndustrialBinAssets,buildIndustrialBins} from './industrial-bin-models.mjs';

export const statusText = {
  normal:'Normal', stockout:'Stockout', attention:'Needs attention', 'over-capacity':'Over capacity',
  'awaiting-reading':'Awaiting reading', unconfigured:'Unconfigured',
};
const colors = {stockout:0xfb6968,normal:0x47bf9f, attention:0xffbf55, 'over-capacity':0xfb6968, 'awaiting-reading':0x8ba0b4};
const projectedColors={normal:0x6be4fa,attention:0xffbc61,'over-capacity':0xff8059,stockout:0xff8059,'awaiting-reading':0x526a83};
const roomYaw=.48, roomPitch=.87;
const angleDifference=(a,b)=>Math.atan2(Math.sin(b-a),Math.cos(b-a));

export function bindWarehouseInput(canvas,{isEnabled,canZoom,select,orbit,zoom}) {
  const contacts=new Map();
  const threshold=contact=>contact.type==='touch'?8:5;
  const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);

  canvas.addEventListener('pointerdown',event=>{
    const {pointerId,pointerType,button,clientX,clientY}=event;
    const existing=contacts.values().next().value;
    if(!isEnabled()||button!==0||!['touch','mouse'].includes(pointerType)||
        (existing&&(existing.type!=='touch'||pointerType!=='touch'))) return;
    canvas.setPointerCapture(pointerId);
    contacts.set(pointerId,{type:pointerType,x:clientX,y:clientY,startX:clientX,startY:clientY,moved:false});
    if(contacts.size>1) {
      for(const contact of contacts.values()) contact.moved=true;
    }
  });

  canvas.addEventListener('pointermove',event=>{
    const contact=contacts.get(event.pointerId);
    if(!contact||!isEnabled()) return;
    const next={x:event.clientX,y:event.clientY};
    if(contacts.size>1) {
      if(contacts.size===2&&canZoom()) {
        const other=[...contacts.values()].find(item=>item!==contact);
        const oldDistance=distance(contact,other), newDistance=distance(next,other);
        if(oldDistance>0&&newDistance>0) zoom(oldDistance/newDistance);
      }
    } else if(contact.moved) {
      orbit(next.x-contact.x,next.y-contact.y);
    } else if(Math.hypot(next.x-contact.startX,next.y-contact.startY)>threshold(contact)) {
      contact.moved=true;
      orbit(next.x-contact.startX,next.y-contact.startY);
    }
    contact.x=next.x;
    contact.y=next.y;
  });

  canvas.addEventListener('pointerup',event=>{
    const contact=contacts.get(event.pointerId);
    if(!contact) return;
    contacts.delete(event.pointerId);
    if(isEnabled()&&!contact.moved&&
        Math.hypot(event.clientX-contact.startX,event.clientY-contact.startY)<=threshold(contact)) {
      select(event.clientX,event.clientY);
    }
  });
  function dropContact(event) {contacts.delete(event.pointerId);}
  canvas.addEventListener('pointercancel',dropContact);
  canvas.addEventListener('lostpointercapture',dropContact);
  canvas.addEventListener('wheel',event=>{
    if(!isEnabled()||!canZoom()) return;
    event.preventDefault();
    zoom(Math.exp(event.deltaY*.001));
  },{passive:false});
  return ()=>contacts.clear();
}

export function warehouseScene(host, {startSite,openSite,pickBin,fallback,warehouseLimit}) {
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-20,20,20,-20,.1,400);
  const renderer = new T.WebGLRenderer({antialias:true,powerPreference:'low-power',alpha:true});
  renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));
  const homeAngle=T.MathUtils.degToRad(indiaFocus.longitude), homePitch=T.MathUtils.degToRad(indiaFocus.latitude);
  const canvas = renderer.domElement;
  canvas.setAttribute('aria-hidden','true');
  host.append(canvas);
  scene.add(new T.HemisphereLight(0xcde5fc,0x516176,2.35));
  const sun = new T.DirectionalLight(0xf2f6ff,2.30);
  sun.position.set(-12,25,8);
  scene.add(sun);
  const layer = new T.Group();
  scene.add(layer);
  const box = new T.BoxGeometry();
  const material = new T.MeshStandardMaterial({roughness:.82});
  const binAssets=createIndustrialBinAssets(material);
  const selectionMaterial = new T.MeshBasicMaterial({color:0x62d6ff,wireframe:true});
  const dummy = new T.Object3D();
  const target = new T.Vector3(), goal = new T.Vector3(), size = new T.Vector2();
  const point = new T.Vector3(), ray = new T.Raycaster(), pointer = new T.Vector2();
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  const labels=[];
  let layout=[], plan, pickMeshes=[], rims, gauges, selection, binLabel;
  let globe, forklifts, mode='site', roomNumber, flight, arrival;
  let liveReadings, scenario, scenarioInput, fitRoom=true;
  let angle=.20, pitch=.35, goalAngle=angle, goalPitch=pitch, span=26, goalSpan=span;
  let cameraTime=0, stageInset=0, requestedInset=0;
  let frame=0, lost=false, motion=!reduced.matches, elapsed=0, previousFrame=0;
  const frameTimes=[];
  let continuousFrames=0;

  function transform({x,y,z,width,height,depth,angle=0}) {
    dummy.position.set(x,y,z);
    dummy.rotation.y=angle;
    dummy.scale.set(width,height,depth);
    dummy.updateMatrix();
    return dummy.matrix;
  }
  function batch(parts,geometry=box,instanceMaterial=material) {
    const mesh = new T.InstancedMesh(geometry,instanceMaterial,parts.length);
    parts.forEach((part,index)=>{
      mesh.setMatrixAt(index,transform(part));
      mesh.setColorAt(index,new T.Color(part.color));
    });
    layer.add(mesh);
    return mesh;
  }
  function addLabel(text,x,y,z) {
    const label=document.createElement('span');
    label.className='zone-label';
    label.textContent=text;
    host.append(label);
    const item={label,position:new T.Vector3(x,y,z),active:true};
    labels.push(item);
    return item;
  }
  function clear() {
    flight=null;
    arrival=null;
    liveReadings=null;
    delete host.dataset.entering;
    host.style.removeProperty('--cloud-opacity');
    if(globe) layer.remove(globe.group);
    if(forklifts) {
      forklifts.dispose();
      layer.remove(forklifts.group);
      forklifts=null;
    }
    layer.traverse(mesh=>{if(mesh.isInstancedMesh) mesh.dispose();});
    layer.clear();
    for(const {label} of labels) label.remove();
    labels.length=0;
    resetInput();
    frameTimes.length=0;
    cameraTime=0;
    previousFrame=0;
    delete host.dataset.forkliftPhases;
    delete host.dataset.frameMs;
  }
  function piece(x,y,z,width,height,depth,color,angle=0) {
    return {x,y,z,width,height,depth,color,angle};
  }
  function lookAtSite(number) {
    const direction=globe.marker(number).normalize();
    const yaw=Math.atan2(direction.x,direction.z);
    return {angle:angle+angleDifference(angle,yaw),pitch:Math.asin(direction.y)};
  }
  function highlightSite() {
    if(!globe) return;
    globe.setHighlight(flight?.number??scenario?.warehouseNumber,flight?0xd8efff:scenario?.color);
  }
  function showSite() {
    clear();
    mode='site';
    globe??=createIndustrialGlobe(warehouseLimit);
    host.dataset.warehouseCount=String(globe.warehouseCount);
    layer.add(globe.group);
    pickMeshes=globe.pickMeshes;
    highlightSite();
    syncProjectionState();
    reset(true);
    refreshViewport();
  }
  function enterSite(number) {
    if(mode!=='site'||!globe||lost) return false;
    if(flight) return true;
    const destination=globe.marker(number);
    if(!destination) return false;
    if(reduced.matches) {
      openSite(number,false);
      return true;
    }
    flight={number,destination,fromAngle:angle,fromPitch:pitch,heading:lookAtSite(number),started:null};
    highlightSite();
    resetInput();
    host.dataset.entering=String(number);
    startSite(number);
    schedule();
    return true;
  }
  function showWarehouse(floorPlan,number,arrive=false) {
    clear();
    mode='inside';
    roomNumber=number;
    plan=floorPlan;
    layout=plan.positions;
    const {width,depth,zones,fixtures,routes,dock}=plan;
    const structure=[
      piece(0,-.30,0,width,.56,depth,0x576f83),
      piece(0,-.62,0,width+.42,.15,depth+.42,0x223348),
      piece(-width/2,.41,0,.20,1.18,depth,0x456780),
      piece(0,.41,-depth/2,width,1.18,.20,0x456780),
      piece(-width/2,1.02,0,.30,.12,depth,0x6c9aaf),
      piece(0,1.02,-depth/2,width,.12,.30,0x6c9aaf),
      ...fixtures,
    ];
    for(let x=-width/2+2;x<width/2-1;x+=5) {
      structure.push(piece(x,.66,-depth/2,.24,1.66,.31,0x6f96a9));
    }
    const dockSide=Math.sign(dock.z)||1, doorsZ=dockSide*(depth/2-.50);
    for(const x of [dock.x-4.2,dock.x,dock.x+4.2]) {
      structure.push(piece(x,.01,doorsZ-dockSide*.9,2.9,.036,1.65,0x706349));
      structure.push(piece(x,1.29,doorsZ,2.7,.24,.36,0x6189a3));
      for(const side of [-1,1]) structure.push(piece(x+side*1.32,.62,doorsZ,.25,1.32,.39,0x6c96b1));
    }
    for(const zone of zones) addLabel(zone.label,zone.x,.13,zone.z-3.4);
    batch(structure);
    ({pickMeshes,rims,gauges}=buildIndustrialBins(layout,binAssets,batch));
    selection=new T.Mesh(box,selectionMaterial);
    selection.visible=false;
    layer.add(selection);
    binLabel=addLabel('',0,0,0);
    binLabel.active=false;
    elapsed=0;
    forklifts=createForklifts(routes,number);
    layer.add(forklifts.group);
    syncProjectionState();
    reset(true);
    if(arrive&&globe&&!reduced.matches) {
      // The roof orientation carries into the cutaway before the camera settles.
      const difference=angleDifference(roomYaw,globe.entryYaw(number));
      const roofYaw=Math.abs(difference)>Math.PI/2?difference-Math.sign(difference)*Math.PI:difference;
      angle=roomYaw+T.MathUtils.clamp(roofYaw,-.72,.72);
      pitch=1.45;
      span=goalSpan*.82;
      arrival={started:null,span,angle,pitch};
      host.style.setProperty('--cloud-opacity','1');
    }
    refreshViewport();
  }
  function update(bins,matches) {
    if(mode!=='inside') return;
    liveReadings={bins,matches};
    paintReadings();
  }
  function syncProjectionState() {
    host.dataset.projection=scenario&&(mode==='site'||roomNumber===scenario.warehouseNumber)?'scenario':'live';
  }
  function setScenario(result) {
    if(scenarioInput===result) return;
    scenarioInput=result;
    const before=scenario?.warehouseNumber;
    scenario=null;
    if(result) {
      const {warehouseNumber,bins}=result;
      const palette=bins.some(bin=>bin.status==='over-capacity'||bin.status==='stockout')?projectedColors['over-capacity']:
        bins.some(bin=>bin.status==='attention')?projectedColors.attention:projectedColors.normal;
      scenario={warehouseNumber,bins:new Map(bins.map(bin=>[bin.id,bin])),color:palette};
    }
    highlightSite();
    syncProjectionState();
    if(mode==='site'&&!flight&&globe&&scenario&&before!==scenario.warehouseNumber) {
      const heading=lookAtSite(scenario.warehouseNumber);
      goalAngle=T.MathUtils.lerp(homeAngle,heading.angle,.20);
      goalPitch=T.MathUtils.lerp(homePitch,heading.pitch,.20);
    }
    if(mode==='inside') paintReadings();
    schedule();
  }
  function paintReadings() {
    if(!liveReadings) return;
    const {bins,matches}=liveReadings;
    const projections=scenario?.warehouseNumber===roomNumber?scenario.bins:null;
    const palette=projections?projectedColors:colors;
    bins.forEach((bin,index)=>{
      const {x,y,z,width,height,depth,angle}=layout[index];
      const reading=projections?projections.get(bin.id):bin;
      const status=reading?.status??'awaiting-reading';
      const color=new T.Color(matches(bin,index)?(palette[status]??0x8ba0b4):0x42596a);
      rims.setColorAt(index,color);
      gauges.setColorAt(index,color);
      const fill=Math.max(.012,Math.min(1,(reading?.weightPercent??0)/100)*height*.73);
      const front=depth*.51;
      gauges.setMatrixAt(index,transform(piece(x+Math.sin(angle)*front,y+height*.1+fill/2,z+Math.cos(angle)*front,width*.55,fill,.033,0,angle)));
    });
    rims.instanceColor.needsUpdate=true;
    gauges.instanceColor.needsUpdate=true;
    gauges.instanceMatrix.needsUpdate=true;
    schedule();
  }
  function draw(time) {
    frame=0;
    if(lost || document.hidden || host.hidden) return;
    const width=host.clientWidth, height=host.clientHeight;
    if(!width || !height) return;
    const step=cameraTime?Math.min(48,time-cameraTime):1000/60;
    cameraTime=time;
    const ease=reduced.matches?1:1-Math.exp(-step/92);
    const aspect=width/height;
    const siteSpan=Math.max(9.25,9.45*height/(width-requestedInset))*Math.min(1,aspect);
    stageInset=T.MathUtils.lerp(stageInset,requestedInset,ease);
    if(flight) {
      flight.started??=time;
      const progress=reduced.matches?1:Math.min(1,(time-flight.started)/1380);
      if(progress===1) {
        const number=flight.number;
        flight=null;
        openSite(number,!reduced.matches);
        return;
      }
      const align=T.MathUtils.smootherstep(progress,0,.69);
      const approach=T.MathUtils.smootherstep(progress,.15,1);
      angle=T.MathUtils.lerp(flight.fromAngle,flight.heading.angle,align);
      pitch=T.MathUtils.lerp(flight.fromPitch,flight.heading.pitch,align);
      target.copy(flight.destination).multiplyScalar(approach);
      span=siteSpan*Math.pow(.032,approach);
      host.style.setProperty('--cloud-opacity',T.MathUtils.smoothstep(progress,.75,.98).toFixed(3));
    } else {
      goalSpan=mode==='site'?siteSpan:(fitRoom?roomSpan(width,height,requestedInset):goalSpan);
      target.lerp(goal,ease);
      if(arrival) {
        arrival.started??=time;
        const progress=reduced.matches?1:Math.min(1,(time-arrival.started)/810);
        const settle=1-Math.pow(1-progress,2.6);
        span=T.MathUtils.lerp(arrival.span,goalSpan,settle);
        angle=T.MathUtils.lerp(arrival.angle,goalAngle,settle);
        pitch=T.MathUtils.lerp(arrival.pitch,goalPitch,settle);
        if(progress===1) {
          arrival=null;
          host.style.removeProperty('--cloud-opacity');
        } else {
          host.style.setProperty('--cloud-opacity',(1-T.MathUtils.smoothstep(progress,0,.55)).toFixed(3));
        }
      } else {
        span=mode==='site'?siteSpan:T.MathUtils.lerp(span,goalSpan,ease);
        angle=T.MathUtils.lerp(angle,goalAngle,ease);
        pitch=T.MathUtils.lerp(pitch,goalPitch,ease);
      }
    }
    renderer.getSize(size);
    if(size.x!==width || size.y!==height) renderer.setSize(width,height,false);
    const half=span/Math.min(1,aspect);
    const shift=half*stageInset/height;
    Object.assign(camera,{left:-half*aspect+shift,right:half*aspect+shift,top:half,bottom:-half});
    camera.updateProjectionMatrix();
    const distance=mode==='site'?109:100;
    camera.position.set(target.x+distance*Math.sin(angle)*Math.cos(pitch),target.y+distance*Math.sin(pitch),target.z+distance*Math.cos(angle)*Math.cos(pitch));
    camera.lookAt(target);
    if(forklifts) {
      if(motion&&previousFrame) {
        const duration=time-previousFrame;
        elapsed+=Math.min(100,duration)/1000;
        frameTimes.push(duration);
        if(frameTimes.length>120) frameTimes.shift();
        if(++continuousFrames%30===0) {
          host.dataset.frameMs=(frameTimes.reduce((sum,value)=>sum+value,0)/frameTimes.length).toFixed(1);
        }
      }
      previousFrame=motion?time:0;
      const phases=forklifts.update(elapsed).join(' · ');
      if(host.dataset.forkliftPhases!==phases) host.dataset.forkliftPhases=phases;
    }
    renderer.render(scene,camera);
    for(const {label,position,active} of labels) {
      point.copy(position).project(camera);
      const labelX=(point.x+1)*width/2;
      label.hidden=!active || Math.abs(point.x)>.95 || Math.abs(point.y)>.95 || labelX>width-stageInset-12;
      label.style.transform='translate('+labelX+'px,'+((1-point.y)*height/2)+'px)';
    }
    host.dataset.drawCalls=renderer.info.render.calls;
    if(flight||arrival||(mode==='inside'&&motion)||target.distanceToSquared(goal)>.0001||
        Math.abs(goalSpan-span)>.012||Math.abs(goalAngle-angle)+Math.abs(goalPitch-pitch)>.001||
        Math.abs(requestedInset-stageInset)>.5) schedule();
  }
  function schedule() {
    if(!frame && !lost && !document.hidden) frame=requestAnimationFrame(draw);
  }
  function focus(zone,index,id) {
    if(mode!=='inside') return;
    fitRoom=zone===null&&index<0;
    if(index>=0) {
      const {x,y,z,width,height,depth,angle}=layout[index];
      goal.set(x,y+height/2,z);
      goalSpan=3.7;
      selection.position.set(x,y+height/2,z);
      selection.scale.set(width*1.13,height*1.09,depth*1.13);
      selection.rotation.y=angle;
      binLabel.position.set(x,y+height+.18,z);
      binLabel.label.textContent=id;
    } else {
      const area=plan.zones[zone];
      goal.set(area?.x??0,0,area?.z??0);
      goalSpan=area?14:roomSpan();
    }
    selection.visible=binLabel.active=index>=0;
    schedule();
  }
  function viewportInset(width=host.clientWidth) {
    const inset=Number.parseFloat(getComputedStyle(host).getPropertyValue('--scene-right-inset'))||0;
    return T.MathUtils.clamp(inset,0,width*(mode==='site'?.43:.28));
  }
  function refreshViewport() {
    requestedInset=viewportInset();
    schedule();
  }
  function roomSpan(width=host.clientWidth,height=host.clientHeight,inset=viewportInset(width)) {
    const {width:floorWidth,depth}=plan;
    if(!width||!height) return Math.hypot(floorWidth,depth)*.37;
    const aspect=width/height;
    const frameWidth=floorWidth*Math.cos(roomYaw)+depth*Math.sin(roomYaw);
    const frameHeight=(floorWidth*Math.sin(roomYaw)+depth*Math.cos(roomYaw))*Math.sin(roomPitch);
    return Math.max(frameWidth*height/(width-inset)/.88,frameHeight/.77)*Math.min(1,aspect)/2;
  }
  function reset(snap=false) {
    if(flight) return;
    goal.set(0,0,0);
    if(mode==='site') {
      const scoped=scenario?.warehouseNumber&&lookAtSite(scenario.warehouseNumber);
      goalAngle=scoped?T.MathUtils.lerp(homeAngle,scoped.angle,.20):homeAngle;
      goalPitch=scoped?T.MathUtils.lerp(homePitch,scoped.pitch,.20):homePitch;
    } else {
      goalAngle=snap?roomYaw:angle+angleDifference(angle,roomYaw);
      goalPitch=roomPitch;
      fitRoom=true;
      goalSpan=roomSpan();
      selection.visible=binLabel.active=false;
    }
    if(snap||reduced.matches) {
      target.copy(goal);
      angle=goalAngle;
      pitch=goalPitch;
      span=goalSpan;
    }
    schedule();
  }
  function setMotion(value) {
    motion=value;
    previousFrame=0;
    schedule();
  }
  function pickAt(clientX,clientY) {
    if(!pickMeshes.length) return;
    const bounds=canvas.getBoundingClientRect();
    pointer.set((clientX-bounds.left)/bounds.width*2-1,1-(clientY-bounds.top)/bounds.height*2);
    ray.setFromCamera(pointer,camera);
    const hit=ray.intersectObjects(pickMeshes,false)[0];
    if(!hit) return;
    if(mode==='inside') {
      pickBin(hit.object.userData.binIndices?.[hit.instanceId]??hit.instanceId);
      return;
    }
    const surface=ray.intersectObject(globe.occluder,false)[0];
    if(surface&&hit.distance>surface.distance+.07) return;
    enterSite(globe.warehouseForHit(hit));
  }
  const resetInput=bindWarehouseInput(canvas,{
    isEnabled:()=>!flight&&!lost,
    canZoom:()=>mode==='inside',
    select:pickAt,
    orbit:(dx,dy)=>{
      if(mode==='site') {
        goalAngle=T.MathUtils.clamp(goalAngle-dx*.0028,homeAngle-.16,homeAngle+.16);
        goalPitch=T.MathUtils.clamp(goalPitch+dy*.0022,homePitch-.12,homePitch+.12);
      } else {
        goalAngle-=dx*.008;
        goalPitch=T.MathUtils.clamp(goalPitch+dy*.005,.30,1.55);
      }
      schedule();
    },
    zoom:factor=>{
      fitRoom=false;
      goalSpan=T.MathUtils.clamp(goalSpan*factor,2.3,55);
      schedule();
    },
  });
  canvas.addEventListener('webglcontextlost',event=>{event.preventDefault();lost=true;resetInput();fallback();});
  new ResizeObserver(refreshViewport).observe(host);
  document.addEventListener('visibilitychange',()=>{previousFrame=0;cameraTime=0;schedule();});
  return {showSite,showWarehouse,focus,update,reset:()=>reset(),enterSite,setMotion,setScenario,refreshViewport};
}
