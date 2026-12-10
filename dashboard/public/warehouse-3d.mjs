import {statusText,warehouseScene} from './warehouse-scene.mjs';
import {binCount,warehouseCount} from './warehouse-seed.mjs';
import {industrialLayout} from './industrial-layout.mjs';
import {formatBinWeight} from './warehouse-weight.mjs';
import {createScenarioPanel} from './industrial-scenario-panel.mjs';
import {setIcon} from './industrial-icons.mjs';
const $=id=>document.getElementById(id);
const number=new Intl.NumberFormat(undefined,{maximumFractionDigits:3});
const fleetSize=Number(new URL(location.href).searchParams.get('warehouses'));
const warehouseLimit=Number.isInteger(fleetSize)&&fleetSize>=1&&fleetSize<=warehouseCount?fleetSize:warehouseCount;
const fleetDescription=number.format(warehouseLimit)+(warehouseLimit===1?' warehouse':' warehouses')+
  ' · '+number.format(warehouseLimit*binCount)+' bin positions';
let bins=[], layout=[], scene, floorPlan, selected=null, layoutKey='', detailsKey='';
let siteNumber=1, arriving=false;
const reduced=matchMedia('(prefers-reduced-motion: reduce)');
let motion=!reduced.matches;
let source=[], warehouse=null, inventory=null, siteMovement=null, pendingSku=null, refreshTimer, pull;
let panel='overview', analyticalMode='overview', scenarioResult=null, appliedProjection=null;
const panelIds={overview:'overview-panel',scenario:'scenario-panel',bins:'bin-inspector',movement:'movement-panel'};
const panelNames={overview:'Warehouse overview',scenario:'Scenario lab',bins:'Bin inspector',movement:'SKU movement'};
const scenarioPanel=createScenarioPanel($('scenario-panel-content'),{
  warehouseLimit,
  onResult(result) {
    scenarioResult=result;
    applyProjection();
  },
  onWarehouseChange(number) {
    if(!warehouse) $('warehouse-number').value=number;
  },
  onOpenWarehouse:openWarehouse,
});

function requestedWarehouse() {
  const value=Number(new URL(location.href).searchParams.get('warehouse'));
  return Number.isInteger(value) && value>=1 && value<=warehouseLimit ? value : null;
}
$('fleet-size-link').href='/industrial-start?warehouses='+warehouseLimit;
document.querySelector('.hud-brand').href='/warehouse-3d?warehouses='+warehouseLimit;
for(let i=1;i<=warehouseLimit;i++) {
  $('warehouse-number').add(new Option('Warehouse '+i,i));
  $('movement-scope').add(new Option('Warehouse '+i,i));
}
function openWarehouse(number) {
  if(!Number.isInteger(number)||number<1||number>warehouseLimit) return;
  if(!scene?.enterSite(number)) show(number,true);
}
function updateOverview() {
  const profiles=inventory?.profiles??[];
  $('warehouse-metrics').hidden=!warehouse;
  if(!warehouse) {
    $('handling-summary').textContent=profiles.length
      ?'Handling speed · '+['Fast','Standard','Slow'].map(speed=>speed+' '+profiles.filter(profile=>profile.profile.startsWith(speed)).length).join(' · ')
      :'';
    return;
  }
  const profile=profiles.find(item=>item.warehouse===warehouse);
  $('handling-summary').textContent=profile?profile.profile+' · '+number.format(profile.pending)+' pending jobs':'';
  $('overview-positions').textContent=number.format(binCount);
  const totals={alerts:0,weight:0,capacity:0,count:0};
  for(const bin of bins) {
    if(['attention','over-capacity','stockout'].includes(bin.status)) totals.alerts++;
    if(bin.hasReading&&Number.isFinite(bin.weightKg)) {
      totals.weight+=bin.weightKg;
      totals.capacity+=bin.capacityKg;
      totals.count++;
    }
  }
  $('overview-alerts').textContent=bins.length?number.format(totals.alerts):'—';
  const utilization=totals.capacity?totals.weight/totals.capacity*100:null;
  $('overview-use').textContent=utilization===null?'—':
    number.format(utilization)+'%'+(totals.count<bins.length?' of reporting bins':'');
  const gauge=$('overview-gauge');
  gauge.hidden=utilization===null;
  gauge.value=Math.min(100,utilization??0);
}
function updateStatus() {
  $('connection').textContent=inventory?'':'Loading inventory…';
  updateOverview();
}
function renderMovement() {
  const container=$('movement-bars');
  const selectedSite=warehouse||Number($('movement-scope').value);
  const readings=warehouse||!selectedSite?inventory:siteMovement;
  if(!readings) {
    $('movement-window').textContent='Units issued';
    container.textContent='Loading movement…';
    return;
  }
  $('movement-window').textContent='Units issued · '+number.format(readings.coverageHours/24)+' days';
  const maximum=Math.max(1,...[...readings.fast,...readings.slow,...readings.constrained].map(row=>row.issued));
  const sections=Object.entries({Fast:readings.fast,Slow:readings.slow,'Supply constrained':readings.constrained}).map(([label,rows])=>{
    const section=document.createElement('section'), heading=document.createElement('h3'), list=document.createElement('ul');
    heading.textContent=label;
    section.append(heading,list);
    for(const row of rows) {
      const item=document.createElement('li'), name=document.createElement(selectedSite?'button':'span');
      name.textContent=row.name;
      if(selectedSite) {
        name.type='button';name.className='btn';setIcon(name,'search','Find '+row.name);
        const caption=document.createElement('span');caption.textContent=row.name;item.append(caption);
        name.addEventListener('click',()=>{
          if(warehouse) findSkuBin(row.id);
          else {
            pendingSku={warehouse:selectedSite,id:row.id};
            openWarehouse(selectedSite);
          }
        });
      }
      const value=document.createElement('small'), bar=document.createElement('progress');
      value.textContent=number.format(row.issued)+' '+row.unit+(row.unmet?' · '+number.format(row.unmet)+' unmet':'');
      bar.max=maximum;bar.value=row.issued;bar.setAttribute('aria-label',row.name+' units issued');
      item.append(name,bar,value);list.append(item);
    }
    if(!rows.length) list.textContent='No qualifying products.';
    return section;
  });
  container.replaceChildren(...sections);
}
function findSkuBin(id) {
  const index=bins.findIndex(bin=>bin.sku.id===id);
  if(index<0) return;
  $('zone').value='';
  $('filter').value='';
  $('query').value=id;
  updateView();
  choose(index);
}
$('movement-scope').addEventListener('change',()=>{
  siteMovement=null;
  renderMovement();
  void refresh();
});
function applyProjection() {
  const next=analyticalMode==='scenario'&&scenarioResult&&
    (!warehouse||scenarioResult.warehouseNumber===warehouse)?scenarioResult:null;
  $('projection-key').hidden=!next;
  if(next) $('projection-key').textContent='Scenario preview · Warehouse '+next.warehouseNumber;
  document.body.dataset.projection=next?'active':'live';
  if(next!==appliedProjection) {
    appliedProjection=next;
    scene?.setScenario(next);
    details();
  }
}
function setPanel(next) {
  panel=next;
  if(next==='overview'||next==='scenario') analyticalMode=next;
  document.body.dataset.panel=next;
  $('hud-panel').hidden=next==='closed';
  if(next!=='closed') $('hud-panel-title').textContent=panelNames[next];
  for(const [key,id] of Object.entries(panelIds)) {
    $(id).hidden=key!==next;
    $('show-'+key).setAttribute('aria-pressed',String(key===next));
  }
  applyProjection();
  if(next==='movement') {
    renderMovement();
    if(!warehouse&&Number($('movement-scope').value)&&!siteMovement) void refresh();
  }
  scene?.refreshViewport();
}
for(const key of Object.keys(panelIds)) {
  $('show-'+key).addEventListener('click',()=>setPanel(panel===key?'closed':key));
}
$('hide-panel').addEventListener('click',()=>setPanel('closed'));

function show(number,navigate=false,arrive=false) {
  warehouse=number;
  arriving=arrive;
  if(number) siteNumber=number;
  document.body.dataset.view=number?'warehouse':'globe';
  $('scene').setAttribute('aria-label',number?'Interactive Warehouse '+number+' floor':'Interactive warehouse map of India');
  if(navigate) {
    const url=new URL(location.href);
    if(number) url.searchParams.set('warehouse',number);
    else url.searchParams.delete('warehouse');
    if(url.href!==location.href) history.pushState(null,'',url);
  }
  selected=null;
  layoutKey='';
  detailsKey='';
  bins=[];
  inventory=null;
  layout=[];
  floorPlan=null;
  $('bins').replaceChildren();
  delete $('bins').dataset.options;
  details();
  $('zone').value='';
  $('filter').value='';
  $('query').value='';
  $('search-status').textContent='';
  $('back-to-site').hidden=!number;
  $('room-controls').hidden=!number;
  $('room-filters').hidden=true;
  $('show-filters').setAttribute('aria-expanded','false');
  $('show-bins').hidden=!number;
  $('movement-scope-label').hidden=Boolean(number);
  scenarioPanel.setWarehouse(number);
  $('warehouse-number').value=!number&&scenarioResult?scenarioResult.warehouseNumber:siteNumber;
  $('view-title').textContent=number?'Warehouse '+number:'India network';
  $('view-subtitle').textContent=number?'':fleetDescription;
  $('view-status').textContent=sceneUnavailable ?
    (number?'3D unavailable. Use search or the bin list.':'3D unavailable. Open a warehouse using the selector.') :
    (number?'Drag to orbit. Pinch or scroll to zoom. Tap or click a bin.':'Drag to explore India. Tap or click a warehouse to enter.');
  $('reset').disabled=sceneUnavailable||Boolean(number&&!source.length);
  $('motion').disabled=sceneUnavailable;
  $('scene').hidden=Boolean(number&&!source.length)||sceneUnavailable;
  if(!number&&!sceneUnavailable) scene?.showSite();
  setPanel(!number&&panel==='bins'?analyticalMode:panel);
  updateStatus();
  void refresh();
}
function renderWarehouse() {
  const dimensions=bins.map(bin=>bin.capacityKg).join(',');
  if(dimensions!==layoutKey) {
    layoutKey=dimensions;
    floorPlan=industrialLayout(bins,warehouse);
    layout=floorPlan.positions;
    $('view-subtitle').textContent=floorPlan.summary;
    $('reset').disabled=sceneUnavailable;
    if(scene&&!sceneUnavailable) {
      $('scene').hidden=false;
      scene.showWarehouse(floorPlan,warehouse,arriving);
      arriving=false;
    }
    if(selected!==null) scene?.focus(currentZone(),selected,bins[selected].id);
  }
  updateView();
  if(pendingSku?.warehouse===warehouse) {
    findSkuBin(pendingSku.id);
    pendingSku=null;
  }
}

function setMotion(value) {
  motion=value;
  setIcon($('motion'),motion?'pause':'play',motion?'Pause forklifts':'Play forklifts');
  scene?.setMotion(motion);
}
$('motion').addEventListener('click',()=>setMotion(!motion));
$('show-filters').addEventListener('click',()=>{
  $('room-filters').hidden=!$('room-filters').hidden;
  $('show-filters').setAttribute('aria-expanded',String(!$('room-filters').hidden));
});
reduced.addEventListener('change',()=>setMotion(!reduced.matches));

$('warehouse-picker').addEventListener('submit',event=>{
  event.preventDefault();
  openWarehouse(Number($('warehouse-number').value));
});
$('back-to-site').addEventListener('click',()=>show(null,true));
window.addEventListener('popstate',()=>show(requestedWarehouse()));
document.querySelector('.hud-brand').addEventListener('click',event=>{
  if(event.metaKey||event.ctrlKey||event.shiftKey||event.altKey) return;
  event.preventDefault();
  if(warehouse) show(null,true);
  else scene?.reset();
});

function updateFullscreen() {
  setIcon($('fullscreen'),document.fullscreenElement?'exit':'fullscreen',document.fullscreenElement?'Exit fullscreen':'Fullscreen');
}
$('fullscreen').hidden=!document.fullscreenEnabled;
$('fullscreen').addEventListener('click',async()=>{
  $('fullscreen-status').textContent='';
  try {
    if(document.fullscreenElement) await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
  } catch {
    $('fullscreen-status').textContent='This window blocks browser fullscreen. Open the demo in a regular browser to hide its chrome.';
  }
});
document.addEventListener('fullscreenchange',updateFullscreen);

function zoneName(zone) {return 'Zone '+String.fromCharCode(65+zone);}
function currentZone() {return $('zone').value===''?null:Number($('zone').value);}
function matches(bin,index) {
  const zone=currentZone(), filter=$('filter').value;
  return (zone===null || zone===layout[index].zone) &&
    (!filter || (filter==='stale'?bin.hasReading && Date.now()-Date.parse(bin.receivedAt)>60000:bin.status===filter));
}
for(let zone=0;zone<5;zone++) $('zone').add(new Option(zoneName(zone),zone));

const svgNs='http://www.w3.org/2000/svg';
function svgEl(tag, attrs = {}) {
  const node = document.createElementNS(svgNs, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, String(value));
  return node;
}
function makeBinArt(bin) {
  const svg = svgEl('svg', { viewBox: '0 0 180 250', class: 'bin-art', 'aria-hidden': 'true' });
  const colors = { normal: '#06e2a0', attention: '#ffb72d', 'over-capacity': '#ff3e5d', 'awaiting-reading': '#4caeff', unconfigured: '#4caeff' };
  const color = colors[bin.status] || '#4caeff';
  const ratio = bin.hasReading ? Math.min(1.2, Math.max(0, bin.weightKg / bin.capacityKg)) : 0;
  const fillHeight = Math.min(104, ratio * 104);
  svg.append(svgEl('ellipse', { cx: 90, cy: 226, rx: 64, ry: 11, fill: color, opacity: .22, filter: 'blur(8px)' }));
  svg.append(svgEl('path', { d: 'M39 35 90 18l51 17-51 18-51-18Z', fill: '#6ca6d8', stroke: '#b7e7ff', 'stroke-width': 3 }));
  svg.append(svgEl('path', { d: 'M39 35v151l51 24V53L39 35Z', fill: '#102a46', stroke: '#83cfff', 'stroke-width': 3, 'fill-opacity': .86 }));
  svg.append(svgEl('path', { d: 'M90 53v157l51-24V35L90 53Z', fill: '#173957', stroke: '#83cfff', 'stroke-width': 3, 'fill-opacity': .76 }));
  svg.append(svgEl('path', { d: 'M47 67v105l37 17V84L47 67Z', fill: '#071a2b', stroke: '#4abaff', 'stroke-width': 2, 'fill-opacity': .82 }));
  svg.append(svgEl('path', { d: 'M96 84v105l37-17V67L96 84Z', fill: '#0a2035', stroke: '#4abaff', 'stroke-width': 2, 'fill-opacity': .82 }));
  if (fillHeight) {
    svg.append(svgEl('path', { d: 'M49 ' + (171-fillHeight) + ' 84 ' + (187-fillHeight) + ' 84 188 49 172Z', fill: color, opacity: .92 }));
    svg.append(svgEl('path', { d: 'M98 ' + (188-fillHeight) + ' 131 ' + (172-fillHeight) + 'v16l-33 16v-16Z', fill: color, opacity: .7 }));
  }
  svg.append(svgEl('path', { d: 'M34 33 90 13l56 20v13l-56 20-56-20V33Z', fill: '#315778', stroke: '#d4f1ff', 'stroke-width': 3 }));
  svg.append(svgEl('path', { d: 'm48 33 42-15 43 15-43 15-42-15Z', fill: '#0c2036', stroke: '#65bcfa', 'stroke-width': 2 }));
  svg.append(svgEl('path', { d: 'M31 190 90 216l59-26v14l-59 29-59-29v-14Z', fill: '#294b68', stroke: '#9bdbff', 'stroke-width': 3 }));
  svg.append(svgEl('path', { d: 'M63 218h54v11H63z', fill: color, opacity: .92 }));
  svg.append(svgEl('path', { d: 'M54 58v117m72-117v117', stroke: '#c5eaff', 'stroke-opacity': .65, 'stroke-width': 2 }));
  return svg;
}

function details() {
  const bin=bins[selected];
  if(!bin) {
    $('details').textContent='Select a bin in the scene or list.';
    detailsKey='';
    return;
  }
  const projection=appliedProjection?.bins?.find(item=>item.id===bin.id);
  const key=JSON.stringify([bin,projection]);
  if(key===detailsKey) return;
  const visual=document.createElement('div');
  visual.className='bin-visual';
  const caption=document.createElement('div');
  const title=document.createElement('h3');
  title.textContent=bin.id;
  const summary=document.createElement('p');
  summary.className='bin-kind';
  summary.textContent=zoneName(layout[selected].zone)+' · '+layout[selected].model;
  const weight=document.createElement('p');
  weight.className='bin-weight';
  weight.textContent=bin.hasReading?formatBinWeight(bin.weightKg,bin.capacityKg):'—';
  const status=document.createElement('p');
  status.className='detail-status';
  status.dataset.state=bin.status;
  status.textContent=statusText[bin.status]??bin.status;
  caption.append(title,weight,summary,status);
  visual.append(makeBinArt(bin),caption);
  const list=document.createElement('dl');
  const values={
    'Product':bin.sku.name,
    'SKU':bin.sku.id,
    'Stock':bin.quantity===null?'Unknown':number.format(bin.quantity)+' '+bin.sku.unit,
    'Capacity':formatBinWeight(bin.capacityKg,bin.capacityKg)+(bin.hasReading?' · '+number.format(bin.weightPercent)+'% full':''),
    ...(projection?{
      'Projected weight':projection.weightKg===null?'Awaiting reading':formatBinWeight(projection.weightKg,bin.capacityKg),
      'Projected status':projection.status==='stockout'?'Stockout':statusText[projection.status]??projection.status,
    }:{}),
    ...(projection?.quantity!=null?{'Projected stock':number.format(projection.quantity)+' '+bin.sku.unit}:{}),
  };
  for(const [key,value] of Object.entries(values)) {
    const term=document.createElement('dt'), description=document.createElement('dd');
    term.textContent=key;
    description.textContent=value;
    list.append(term,description);
  }
  const gauge=document.createElement('progress');
  gauge.className='detail-meter';
  gauge.dataset.state=bin.status;
  gauge.max=100;
  gauge.value=Math.min(100,bin.weightPercent??0);
  gauge.hidden=!bin.hasReading;
  gauge.setAttribute('aria-label','Percent of rated weight');
  $('details').replaceChildren(visual,gauge,list);
  detailsKey=key;
}
function refreshList() {
  const options=bins.flatMap((bin,index)=>matches(bin,index)?
    [new Option(bin.id+' · '+bin.sku.name,index)]:[]);
  const key=JSON.stringify(options.map(option=>option.text));
  if($('bins').dataset.options!==key) {
    $('bins').replaceChildren(...options);
    $('bins').dataset.options=key;
  }
  $('bins').value=selected===null?'':String(selected);
  details();
}
function choose(index) {
  if(!bins[index]) return;
  selected=index;
  setPanel('bins');
  $('search-status').textContent='';
  refreshList();
  scene?.focus(currentZone(),index,bins[index].id);
}
$('search').addEventListener('submit',event=>{
  event.preventDefault();
  const query=$('query').value.trim().toLowerCase().replace(/^([0-9]+)$/,(_,n)=>'bin-'+n.padStart(3,'0'));
  const index=bins.findIndex(bin=>bin.id.toLowerCase()===query||bin.sku.id.toLowerCase()===query||bin.sku.name.toLowerCase().includes(query));
  if(index<0) {$('search-status').textContent='No matching bin or product.';return;}
  $('zone').value='';
  $('filter').value='';
  scene?.update(bins,matches);
  choose(index);
});
$('bins').addEventListener('change',()=>{if($('bins').value!=='') choose(Number($('bins').value));});
$('zone').addEventListener('change',()=>{
  selected=null;
  scene?.focus(currentZone(),-1);
  updateView();
});
$('filter').addEventListener('change',updateView);
$('reset').addEventListener('click',()=>{
  selected=null;
  $('zone').value='';
  $('filter').value='';
  scene?.reset();
  updateView();
});
function updateView() {refreshList();scene?.update(bins,matches);}
let sceneUnavailable=false;
function fallback() {
  sceneUnavailable=true;
  $('motion').disabled=true;
  $('reset').disabled=true;
  $('scene').hidden=true;
  $('view-status').textContent=warehouse?'3D unavailable. Use search or the bin list.':'3D unavailable. Open a warehouse using the selector.';
}
try {
  scene=warehouseScene($('scene'), {
    warehouseLimit,
    startSite:number=>{
      $('view-status').textContent='Entering Warehouse '+number+'…';
      $('warehouse-number').value=number;
    },
    openSite:(number,arrive)=>show(number,true,arrive),pickBin:choose,fallback,
  });
} catch(error) {
  console.error('Industrial SmartBin 3D could not start.',error);
  fallback();
}
setMotion(motion);
show(requestedWarehouse());
async function refresh() {
  clearTimeout(refreshTimer);
  pull?.abort();
  const request=new AbortController(), scope=warehouse;
  pull=request;
  const deadline=setTimeout(()=>request.abort(),15000);
  try {
    const movementSite=!scope&&panel==='movement'?Number($('movement-scope').value):0;
    const read=async selection=>{
      const query=new URLSearchParams({warehouses:warehouseLimit,warehouse:selection});
      const response=await fetch('/api/industrial/inventory?'+query,{signal:request.signal});
      if(!response.ok) throw Error('Inventory unavailable');
      return response.json();
    };
    const [data,movementData]=await Promise.all([read(scope??0),movementSite?read(movementSite):null]);
    if(pull!==request) return;
    const changed=inventory?.hour!==data.hour||siteMovement?.hour!==movementData?.hour;
    inventory=data;
    if(movementSite) siteMovement=movementData;
    if(data.measured) source=data.measured;
    if(scope) {
      bins=data.bins;
      if(scope===1) bins=bins.map((bin,index)=>({...bin,...source[index]}));
      renderWarehouse();
    }
    if(panel==='movement'&&changed) renderMovement();
    updateStatus();
  } catch {
    if(pull===request) $('connection').textContent=inventory?'Connection lost. Showing last inventory.':
      'Warehouse data unavailable. Check that the SmartBin services are running.';
  } finally {
    clearTimeout(deadline);
    if(pull===request) refreshTimer=setTimeout(refresh,3000);
  }
}
