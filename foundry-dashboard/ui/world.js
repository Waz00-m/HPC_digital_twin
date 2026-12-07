export default function(component) {
  const {parentElement, data, setTriggerValue} = component;
  const root = parentElement.querySelector('.world');
  if (root._world) { root._world.receive(data); return; }
  const useAtlas=!!data.atlas&&supportsOfflineAtlas();
  const L=useAtlas?createAtlasAPI(window.L,root,data):window.L;
  const $ = selector => root.querySelector(selector);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const money = value => new Intl.NumberFormat('en-IN',{style:'currency',currency:'INR',maximumFractionDigits:0}).format(value);
  const num = value => Number(value || 0).toLocaleString('en-IN',{maximumFractionDigits:2});
  const ICONS = {
    close:'<path d="m6 6 12 12M18 6 6 18"/>',
    foundry:'<path d="M3 21V10l6 3V8l6 4V5h4v16H3Z"/><path d="M7 17h1m3 0h1m3 0h1M16 5V2h2v3"/>',
    scrapyard:'<path d="m8 4 3-2 4 7h-4m8 2 3 2-4 7-2-4M8 20H4l-3-7 4 1"/><path d="m5 14 3-5m7 8h-5m5-8 4 2"/>',
    home:'<path d="M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6"/>',
    evidence:'<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
    settings:'<path d="M4 7h7m5 0h4M4 17h3m5 0h8"/><circle cx="13.5" cy="7" r="2.5"/><circle cx="9.5" cy="17" r="2.5"/>',
    reports:'<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6Z"/><path d="M14 3v6h6M8 17v-3m4 3v-5m4 5v-2"/>',
    map:'<path d="m3 5 6-2 6 2 6-2v16l-6 2-6-2-6 2V5Zm6-2v16m6-14v16"/>',
    recovery:'<path d="M4 8H2V3m0 5a10 10 0 1 1 1 10M12 7v5l3 2"/>'
  };
  const icon = key => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[key] || ICONS.foundry}</svg>`;
  const colour = {foundry:'#225adc',scrapyard:'#b0752e'};
  const GRID_ZOOM = 8;
  const GRID_PITCH = 36;
  const CONNECT_TARGET_RADIUS_PX = 18;
  const DROP_SETTLE_MS = 210;
  const storageKey = 'foundry-world-v3';
  const oldStorageKey = 'foundry-world-v2';
  const contextDefaults = {hubs:true,vehicles:true,networks:true,hub_names:false,urban:true,waste:false,heat:false,names:false};
  const provenanceEntry=(kind,basis)=>({class:kind,basis,source_ids:[]});
  const provenanceMap=(keys,existing={},kind='illustrative_default',basis='Illustrative simulator starting value')=>Object.fromEntries(keys.map(key=>[key,existing?.[key]||provenanceEntry(kind,basis)]));
  const editedProvenance=()=>provenanceEntry('scenario_assumption','Edited by user for this scenario');
  let state = {facilities:[],edges:[],assumptions:{...data.assumptions},provenance:{assumptions:provenanceMap(Object.keys(data.assumptions))},layers:{...contextDefaults},view:null,waste_material:'aluminium_scrap',geography:true,migration:{archive:[],pending:[]}};
  let legacyCandidate = null;
  try {
    const current = JSON.parse(sessionStorage.getItem(storageKey) || 'null');
    if(current && current.schemaVersion===3 && current.layout){
      state={...state,...current,layers:{...contextDefaults,...(current.layers||{})},migration:current.migration||{archive:[],pending:[]},facilities:[],edges:current.layout.edges||[]};
      state.provenance={assumptions:provenanceMap(Object.keys(state.assumptions),current.provenance?.assumptions)};
      state.facilities=(current.layout.nodes||[]).map(node=>{
        const defaults=data.profiles[node.type];
        const keys=Object.keys(defaults).filter(key=>key!=='label'&&key!=='description');
        return {...defaults,...(node.properties||{}),id:node.id,type:node.type,name:node.name||defaults.label,
          provenance:{properties:provenanceMap(keys,node.provenance?.properties)},
          cellX:node.position.cellX,cellY:node.position.cellY,lat:node.geoContext?.latitude,lng:node.geoContext?.longitude};
      });
    } else {
      legacyCandidate=JSON.parse(sessionStorage.getItem(oldStorageKey)||'null');
      if(legacyCandidate){
        state={...state,assumptions:{...state.assumptions,...legacyCandidate.assumptions},layers:{...contextDefaults,...(legacyCandidate.layers||{}),hubs:true,vehicles:true,networks:true,urban:true},view:legacyCandidate.view||null,waste_material:legacyCandidate.waste_material||'aluminium_scrap'};
        for(const key of Object.keys(legacyCandidate.assumptions||{}))if(state.provenance.assumptions[key])state.provenance.assumptions[key]=provenanceEntry('scenario_assumption','Carried from the user\'s earlier saved scenario');
        // The old screenshots placed scrap-only plants. Carry those settings forward;
        // all semantically retired nodes stay in a recoverable archive for explicit review.
        state.migration={archive:[],pending:[],sourceSchema:'foundry-world-v2'};
      }
    }
  } catch { legacyCandidate=null; }
  delete state.layers.bauxite; delete state.layers.mines;
  $('.brand-icon').innerHTML=icon('foundry'); $('#home').innerHTML=icon('home');
  for(const control of root.querySelectorAll('[data-toolbar-icon]'))control.innerHTML=icon(control.dataset.toolbarIcon);

  let selected=null, placing=null, panel=null, result=null, lastRun=null, running=false, paused=false;
  // Source context is revealed only after playback completes, never on load.
  let evidenceRevealed=false,evidenceRevealTimer=null;
  let timer=null, index=0, subtotal=0, noticeTimer=null, suppressToolClickUntil=0;
  let toolGesture=null, ghost=null, previewMarker=null, previewLine=null, previewFrame=0, queuedPointer=null;
  const markers=new Map(), aggregateMarkers=new Map(), contextMarkers=new Map(), overlay=L.layerGroup(), routes=L.layerGroup(), previews=L.layerGroup();
  let clusterMode=false;
  const map=L.map($('#map'),{zoomControl:false,attributionControl:true,minZoom:3,maxZoom:17,scrollWheelZoom:true,preferCanvas:true});
  const evidencePane=map.createPane('publishedEvidence');
  evidencePane.classList.add('evidence-pane');evidencePane.style.zIndex=map.isAtlas?'5':'450';
  L.control.zoom({position:'topright'}).addTo(map);
  // Local satellite tiles and vectors; no internet tile/geocoding service.
  const boundary=L.geoJSON(data.boundary,{style:{color:useAtlas?'#e8e9c9':'#6b927e',weight:1.5,fillColor:'#e8efdf',fillOpacity:useAtlas?0:1},interactive:false});
  const offlineStates=L.geoJSON(data.states,{style:{color:useAtlas?'#dedec2':'#a2b9a8',weight:.6,fillColor:'#e2ecd9',fillOpacity:useAtlas?0:.28},interactive:false});
  const geography=L.layerGroup([boundary,offlineStates]);
  map.attributionControl.addAttribution('Offline vector map · geoBoundaries / DataMeet / ECI · CC BY 2.5 IN');
  if(state.geography!==false)geography.addTo(map);
  overlay.addTo(map);routes.addTo(map);previews.addTo(map);
  if(!useAtlas){root.querySelector('#atlas-controls').hidden=true;root.querySelector('#atlas-note').textContent='Flat offline vector fallback · this browser does not support WebGL 3D maps.';}
  if(state.view)map.setView(state.view.center,state.view.zoom);else map.fitBounds(boundary.getBounds(),{paddingTopLeft:[160,110],paddingBottomRight:[30,80]});

  const save=()=>{
    state.view={center:[map.getCenter().lat,map.getCenter().lng],zoom:map.getZoom()};
    const layout={gridPitch:GRID_PITCH,gridZoom:GRID_ZOOM,nodes:state.facilities.map(node=>{
      const properties={};for(const key of Object.keys(data.profiles[node.type]))if(key!=='label'&&key!=='description')properties[key]=node[key];
      return {id:node.id,type:node.type,name:node.name,position:{cellX:node.cellX,cellY:node.cellY},
        geoContext:typeof node.lat==='number'&&typeof node.lng==='number'?{latitude:node.lat,longitude:node.lng,evidencePlaceIds:node.evidencePlaceIds||[]}:null,
        properties,provenance:{properties:provenanceMap(Object.keys(properties),node.provenance?.properties)}};
    }),edges:state.edges};
    const saved={schemaVersion:3,layout,assumptions:state.assumptions,
      provenance:{assumptions:provenanceMap(Object.keys(state.assumptions),state.provenance?.assumptions)},layers:state.layers,view:state.view,
      waste_material:state.waste_material,geography:state.geography,scrapContextVersion:2,migration:state.migration};
    try{sessionStorage.setItem(storageKey,JSON.stringify(saved));}catch{toast('Browser storage is full. Download a scenario backup before continuing.');}
  };
  map.on('moveend',save);
  const toast=message=>{const notice=$('#notice');notice.textContent=message;notice.hidden=false;clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>notice.hidden=true,5600);};

  function inRing(x,y,ring){let inside=false;for(let i=0,j=ring.length-1;i<ring.length;j=i++){const [xi,yi]=ring[i],[xj,yj]=ring[j];if(((yi>y)!==(yj>y))&&(x<(xj-xi)*(y-yi)/(yj-yi)+xi))inside=!inside;}return inside;}
  function onLand(lat,lng){return data.boundary.features.some(feature=>{const polys=feature.geometry.type==='Polygon'?[feature.geometry.coordinates]:feature.geometry.coordinates;return polys.some(poly=>inRing(lng,lat,poly[0])&&!poly.slice(1).some(hole=>inRing(lng,lat,hole)));});}
  function cellFor(latlng){const p=map.project(latlng,GRID_ZOOM);return {cellX:Math.round(p.x/GRID_PITCH),cellY:Math.round(p.y/GRID_PITCH)};}
  function latLngFor(cellX,cellY){const ll=map.unproject([cellX*GRID_PITCH,cellY*GRID_PITCH],GRID_ZOOM);return {lat:ll.lat,lng:ll.lng};}
  function sameCell(a,b){return a.cellX===b.cellX&&a.cellY===b.cellY;}
  function occupied(cell,ignoreId=null){return state.facilities.some(node=>node.id!==ignoreId&&node.cellX===cell.cellX&&node.cellY===cell.cellY);}
  function legalCell(cell,ignoreId=null){const ll=latLngFor(cell.cellX,cell.cellY);return !occupied(cell,ignoreId)&&onLand(ll.lat,ll.lng);}
  function nearestCell(latlng,ignoreId=null){
    const center=cellFor(latlng);
    if(legalCell(center,ignoreId))return {...center,valid:true,...latLngFor(center.cellX,center.cellY)};
    for(let radius=1;radius<=8;radius++){
      const candidates=[];
      for(let dx=-radius;dx<=radius;dx++)for(let dy=-radius;dy<=radius;dy++)if(Math.max(Math.abs(dx),Math.abs(dy))===radius){const cell={cellX:center.cellX+dx,cellY:center.cellY+dy};if(legalCell(cell,ignoreId)){const ll=latLngFor(cell.cellX,cell.cellY);const projected=map.project([latlng.lat,latlng.lng],GRID_ZOOM),target=map.project([ll.lat,ll.lng],GRID_ZOOM);candidates.push({...cell,...ll,distance:projected.distanceTo(target)});}}
      if(candidates.length)return candidates.sort((a,b)=>a.distance-b.distance)[0];
    }
    return {...center,valid:false,...latLngFor(center.cellX,center.cellY)};
  }
  function createNode(type,cell,name){const p=data.profiles[type],ll=latLngFor(cell.cellX,cell.cellY),count=state.facilities.filter(node=>node.type===type).length+1,keys=Object.keys(p).filter(key=>key!=='label'&&key!=='description');
    const node={...structuredClone(p),id:crypto.randomUUID(),type,name:name||`${p.label} ${count}`,cellX:cell.cellX,cellY:cell.cellY,lat:ll.lat,lng:ll.lng,provenance:{properties:provenanceMap(keys)}};
    state.facilities.push(node);return node;
  }
  function fitNodeTypeCount(type){return state.facilities.filter(node=>node.type===type).length;}
  function nodeIcon(node,active=false){const port=node.type==='scrapyard'?'out':'in';const cls=active?' active':'';return L.divIcon({className:'facility-marker',html:`<div class="facility-pin${cls}" style="--pin:${colour[node.type]}">${icon(node.type)}<i class="node-port ${port}" aria-hidden="true"></i></div>`,iconSize:[48,48],iconAnchor:[24,24]});}
  function dropIcon(type,valid){return L.divIcon({className:`drop-preview ${valid?'valid':'invalid'}`,html:`<div class="facility-pin" style="--pin:${colour[type]}">${icon(type)}</div>`,iconSize:[48,48],iconAnchor:[24,24]});}
  function edgeBetween(sourceId,targetId){return state.edges.some(edge=>edge.fromNodeId===sourceId&&edge.toNodeId===targetId);}
  function stopPlayback(){clearInterval(timer);timer=null;running=false;paused=false;$('#pause').textContent='Pause';syncMarkers();}
  function invalidate(){if(running)stopPlayback();result=null;state.requestId=null;$('#playback').hidden=true;setEvidenceRevealed(false);routes.clearLayers();$('#run-subtitle').textContent='Connect scrapyards to foundries for finite scrap flow';$('#run').textContent='Run simulation';save();}
  function drawEdges(){routes.clearLayers();if(clusterMode)return;for(const edge of state.edges){const from=state.facilities.find(node=>node.id===edge.fromNodeId),to=state.facilities.find(node=>node.id===edge.toNodeId);if(!from||!to)continue;L.polyline([[from.lat,from.lng],[to.lat,to.lng]],{color:'#2762d5',weight:3,opacity:.78,interactive:true,className:'network-edge'}).on('click',()=>{selectedEdge=edge.id;showPanel('connection');}).addTo(routes);}}
  function syncClusters(){for(const marker of aggregateMarkers.values())map.removeLayer(marker);aggregateMarkers.clear();const buckets=new Map();
    for(const node of state.facilities){const point=map.latLngToContainerPoint([node.lat,node.lng]),key=`${Math.floor(point.x/68)}:${Math.floor(point.y/68)}`;if(!buckets.has(key))buckets.set(key,[]);buckets.get(key).push(node);}
    for(const [key,nodes] of buckets){const lat=nodes.reduce((sum,node)=>sum+node.lat,0)/nodes.length,lng=nodes.reduce((sum,node)=>sum+node.lng,0)/nodes.length,foundries=nodes.filter(node=>node.type==='foundry').length,yards=nodes.length-foundries;
      const marker=L.marker([lat,lng],{keyboard:true,title:`${nodes.length} scenario sites · ${foundries} foundries · ${yards} scrapyards`,alt:`Cluster of ${nodes.length} scenario sites`,icon:L.divIcon({className:'node-cluster',html:`<span>${nodes.length}</span><small>sites</small>`,iconSize:[54,54],iconAnchor:[27,27]})}).addTo(map);
      marker.on('click',()=>{const bounds=L.latLngBounds(nodes.map(node=>[node.lat,node.lng]));if(bounds.getNorthEast().equals(bounds.getSouthWest()))map.setView(bounds.getCenter(),Math.min(17,map.getZoom()+2));else map.fitBounds(bounds,{padding:[80,80],maxZoom:Math.min(10,map.getZoom()+3)});});aggregateMarkers.set(key,marker);
    }
  }
  let selectedEdge=null;
  function syncMarkers(){
    const shouldCluster=state.facilities.length>80&&map.getZoom()<6;
    if(shouldCluster){for(const marker of markers.values())map.removeLayer(marker);markers.clear();clusterMode=true;syncClusters();}
    else{clusterMode=false;for(const marker of aggregateMarkers.values())map.removeLayer(marker);aggregateMarkers.clear();}
    if(shouldCluster){
      const foundries=fitNodeTypeCount('foundry'),yards=fitNodeTypeCount('scrapyard');$('#foundry-count').textContent=`Foundries ${foundries} / 50`;$('#yard-count').textContent=`Scrapyards ${yards} · unlimited`;$('#facility-count').textContent=`${foundries} foundry${foundries===1?'':'s'} · ${yards} scrapyard${yards===1?'':'s'}`;$('#run-dock').hidden=!state.facilities.length||running;$('#hint').hidden=!placing&&(!!state.facilities.length||(evidenceRevealed&&Object.values(state.layers).some(Boolean)));$('#migration-tool').hidden=!(state.migration?.pending?.length);for(const button of root.querySelectorAll('[data-type="foundry"]'))button.disabled=foundries>=50;drawEdges();return;
    }
    for(const [id,marker] of markers)if(!state.facilities.some(node=>node.id===id)){map.removeLayer(marker);markers.delete(id);}
    for(const node of state.facilities){let marker=markers.get(node.id);if(!marker){marker=L.marker([node.lat,node.lng],{icon:nodeIcon(node),draggable:true,keyboard:true,title:`${node.name} · ${node.type}`,alt:`${node.name} · ${node.type}`}).addTo(map);
      marker.on('click',()=>{selected=node.id;showPanel('facility');syncMarkers();});
      let original=null;
      marker.on('dragstart',()=>{original={cellX:node.cellX,cellY:node.cellY,lat:node.lat,lng:node.lng};previewLine=null;previews.clearLayers();});
      marker.on('drag',()=>{const ll=marker.getLatLng(),candidate=findConnectionTarget(node,marker);if(candidate){showConnectionPreview(node,candidate);return;}const snap=nearestCell(ll,node.id);if(!previewMarker)previewMarker=L.marker([snap.lat,snap.lng],{icon:dropIcon(node.type,snap.valid),interactive:false,zIndexOffset:1000}).addTo(previews);else previewMarker.setLatLng([snap.lat,snap.lng]).setIcon(dropIcon(node.type,snap.valid));});
      marker.on('dragend',()=>{const ll=marker.getLatLng(),candidate=findConnectionTarget(node,marker);previews.clearLayers();previewMarker=null;previewLine=null;
        if(candidate){marker.setLatLng([node.lat,node.lng]);if(edgeBetween(node.type==='scrapyard'?node.id:candidate.id,node.type==='foundry'?node.id:candidate.id)){toast('These sites are already connected.');return;}if(node.type==='scrapyard')addEdge(node,candidate);else addEdge(candidate,node);return;}
        const snap=nearestCell(ll,node.id);if(!snap.valid){node.cellX=original.cellX;node.cellY=original.cellY;node.lat=original.lat;node.lng=original.lng;marker.setLatLng([node.lat,node.lng]);toast('No open grid cell on land was available there. The site returned to its previous cell.');return;}
        node.cellX=snap.cellX;node.cellY=snap.cellY;node.lat=snap.lat;node.lng=snap.lng;refreshDerivedDistances(state.facilities,state.edges,node.id);marker.setLatLng([node.lat,node.lng]);marker.getElement()?.classList.add('settle');setTimeout(()=>marker.getElement()?.classList.remove('settle'),DROP_SETTLE_MS);invalidate();syncMarkers();if(panel==='facility'&&selected===node.id)showPanel('facility');
      });markers.set(node.id,marker);
    }marker.setIcon(nodeIcon(node,selected===node.id));marker.setLatLng([node.lat,node.lng]);}
    const foundries=fitNodeTypeCount('foundry'),yards=fitNodeTypeCount('scrapyard');
    $('#foundry-count').textContent=`Foundries ${foundries} / 50`;$('#yard-count').textContent=`Scrapyards ${yards} · unlimited`;
    for(const button of root.querySelectorAll('[data-type="foundry"]')){button.disabled=foundries>=50;button.title=foundries>=50?'Foundry limit reached (50)':'Drag Aluminium foundry onto the map, or select then click';}
    $('#facility-count').textContent=`${foundries} foundry${foundries===1?'':'s'} · ${yards} scrapyard${yards===1?'':'s'}`;
    $('#run-dock').hidden=!state.facilities.length||running;
    $('#hint').hidden=!placing&&(!!state.facilities.length||(evidenceRevealed&&Object.values(state.layers).some(Boolean)));
    $('#migration-tool').hidden=!(state.migration?.pending?.length);
    drawEdges();
  }
  function choose(type){placing=placing===type?null:type;for(const button of root.querySelectorAll('[data-type]'))button.setAttribute('aria-pressed',String(button.dataset.type===placing));$('#map').classList.toggle('map-crosshair',!!placing);$('#hint').hidden=false;$('#hint').textContent=placing?`Click India to place ${data.profiles[placing].label.toLowerCase()}. Sites snap to the invisible grid. Esc cancels.`:'Choose a site type, then click or drag it onto the map.';}
  function place(type,lat,lng,knownCell=null){
    if(running)return toast('Finish the run before changing the scenario.');
    if(type==='foundry'&&fitNodeTypeCount('foundry')>=50)return toast('This scenario already has the maximum 50 foundries. Scrapyards remain unlimited.');
    const snap=knownCell?{...knownCell,...latLngFor(knownCell.cellX,knownCell.cellY),valid:legalCell(knownCell)}:nearestCell({lat,lng});
    if(!snap.valid)return toast('Choose an open grid cell on land inside the India outline.');
    const node=createNode(type,snap);selected=node.id;choose(null);invalidate();syncMarkers();showPanel('facility');
  }
  function beginToolDrag(event,button){if(event.button!==0||running||button.disabled)return;toolGesture={type:button.dataset.type,startX:event.clientX,startY:event.clientY,moved:false,button,pointerId:event.pointerId};button.setPointerCapture?.(event.pointerId);}
  function processToolPointer(event){if(!toolGesture||event.pointerId!==toolGesture.pointerId)return;const dx=event.clientX-toolGesture.startX,dy=event.clientY-toolGesture.startY;if(!toolGesture.moved&&Math.hypot(dx,dy)<7)return;
    toolGesture.moved=true;toolGesture.button.classList.add('dragging-source');if(!ghost){ghost=document.createElement('div');ghost.className='drop-ghost';ghost.style.setProperty('--pin',colour[toolGesture.type]);ghost.innerHTML=icon(toolGesture.type);root.appendChild(ghost);}
    ghost.style.left=`${event.clientX}px`;ghost.style.top=`${event.clientY}px`;queuedPointer={x:event.clientX,y:event.clientY,type:toolGesture.type};if(!previewFrame)previewFrame=requestAnimationFrame(updatePlacementPreview);
  }
  function updatePlacementPreview(){previewFrame=0;if(!queuedPointer)return;const {x,y,type}=queuedPointer;const rect=$('#map').getBoundingClientRect();
    if(x<rect.left||x>rect.right||y<rect.top||y>rect.bottom){if(previewMarker){previews.clearLayers();previewMarker=null;}return;}
    const ll=map.containerPointToLatLng([x-rect.left,y-rect.top]),snap=nearestCell(ll);if(!previewMarker)previewMarker=L.marker([snap.lat,snap.lng],{icon:dropIcon(type,snap.valid),interactive:false,zIndexOffset:1000}).addTo(previews);else previewMarker.setLatLng([snap.lat,snap.lng]).setIcon(dropIcon(type,snap.valid));
  }
  function endToolPointer(event){if(!toolGesture||event.pointerId!==toolGesture.pointerId)return;const gesture=toolGesture;toolGesture=null;gesture.button.classList.remove('dragging-source');
    if(gesture.moved){suppressToolClickUntil=performance.now()+500;const rect=$('#map').getBoundingClientRect();if(event.clientX>=rect.left&&event.clientX<=rect.right&&event.clientY>=rect.top&&event.clientY<=rect.bottom){const raw=map.containerPointToLatLng([event.clientX-rect.left,event.clientY-rect.top]);const snap=nearestCell(raw);if(snap.valid)place(gesture.type,snap.lat,snap.lng,{cellX:snap.cellX,cellY:snap.cellY});else toast('Drop preview is not a legal open grid cell.');}
      previews.clearLayers();previewMarker=null;ghost?.remove();ghost=null;queuedPointer=null;
    }
  }
  $('#tools').innerHTML=Object.entries(data.profiles).map(([type,profile])=>`<button class="tool btn" data-type="${type}" aria-pressed="false" title="Drag ${esc(profile.label)} onto the map, or select then click">${icon(type)}<span>${esc(profile.label)}</span></button>`).join('');
  for(const button of root.querySelectorAll('[data-type]')){
    button.addEventListener('pointerdown',event=>beginToolDrag(event,button));
    button.addEventListener('pointermove',processToolPointer);
    button.addEventListener('pointerup',endToolPointer);
    button.addEventListener('pointercancel',event=>{if(toolGesture){toolGesture.button.classList.remove('dragging-source');toolGesture=null;ghost?.remove();ghost=null;previews.clearLayers();previewMarker=null;}});
    button.onclick=()=>{if(performance.now()<suppressToolClickUntil)return;if(button.disabled)return;choose(button.dataset.type);};
  }
  map.on('click',event=>{if(placing)place(placing,event.latlng.lat,event.latlng.lng);});
  $('#home').onclick=()=>map.fitBounds(boundary.getBounds(),{paddingTopLeft:[155,100],paddingBottomRight:[30,70]});

  function findConnectionTarget(node,marker){const p=map.latLngToContainerPoint(marker.getLatLng());let best=null,bestDistance=CONNECT_TARGET_RADIUS_PX;for(const candidate of state.facilities){if(candidate.id===node.id)continue;const compatible=(node.type==='scrapyard'&&candidate.type==='foundry')||(node.type==='foundry'&&candidate.type==='scrapyard');if(!compatible)continue;const q=map.latLngToContainerPoint([candidate.lat,candidate.lng]),d=p.distanceTo(q);if(d<bestDistance){best=candidate;bestDistance=d;}}return best;}
  function showConnectionPreview(node,target){previews.clearLayers();previewMarker=null;const yard=node.type==='scrapyard'?node:target,foundry=node.type==='foundry'?node:target;previewLine=L.polyline([[yard.lat,yard.lng],[foundry.lat,foundry.lng]],{color:'#5792ff',weight:5,opacity:.82,dashArray:'5 7',interactive:false,className:'connection-preview'}).addTo(previews);}
  function estimateDistance(a,b){const rad=v=>v*Math.PI/180,lat1=rad(a.lat),lat2=rad(b.lat),dlat=lat2-lat1,dlon=rad(b.lng-a.lng),h=Math.sin(dlat/2)**2+Math.cos(lat1)*Math.cos(lat2)*Math.sin(dlon/2)**2;return 6371.0088*2*Math.asin(Math.min(1,Math.sqrt(h)));}
  function addEdge(yard,foundry){
    if(yard.type!=='scrapyard'||foundry.type!=='foundry')return toast('Only scrapyard output can feed a foundry input.');
    if(edgeBetween(yard.id,foundry.id))return toast('These sites are already connected.');
    const straight=estimateDistance(yard,foundry);state.edges.push({id:crypto.randomUUID(),fromNodeId:yard.id,fromPortId:'scrap-output',toNodeId:foundry.id,toPortId:'scrap-input',capacity_tpd:25,distance_km:Number(straight.toFixed(2)),distance_basis:'Map-pin straight-line distance; no road route',provenance:{capacity_tpd:provenanceEntry('illustrative_default','Illustrative connection capacity'),distance_km:provenanceEntry('derived_value','Calculated from map-pin separation; straight-line only')}});
    invalidate();syncMarkers();if(panel==='facility'&&(selected===yard.id||selected===foundry.id))showPanel('facility');toast(`Connected ${yard.name} to ${foundry.name}. Edge capacity and distance remain editable assumptions.`);
  }

  const field=(key,label,value,min=0,max=1000000,step='any',help='')=>`<label class="field">${label}<input class="input input-sm" data-field="${key}" type="number" min="${min}" max="${max}" step="${step}" value="${esc(value)}" required>${help?`<small>${help}</small>`:''}</label>`;
  const gradeChecks=(selectedGrades)=>`<div class="grade-list">${['mixed','sorted','clean'].map(grade=>`<label class="grade-option"><input type="checkbox" class="checkbox checkbox-xs" data-grade="${grade}" ${selectedGrades.includes(grade)?'checked':''}>${grade[0].toUpperCase()+grade.slice(1)}</label>`).join('')}</div>`;
  function edgeRows(node,editable=true){const relevant=state.edges.filter(edge=>node.type==='scrapyard'?edge.fromNodeId===node.id:edge.toNodeId===node.id);if(!relevant.length)return '<p class="empty-copy">No material route connected.</p>';return relevant.map(edge=>{const other=state.facilities.find(item=>item.id===(node.type==='scrapyard'?edge.toNodeId:edge.fromNodeId));if(!other)return '';return `<div class="connection-row"><span>${node.type==='scrapyard'?'→':'←'} ${esc(other.name)}<small>${num(edge.capacity_tpd)} t/day edge · ${num(edge.distance_km)} km straight-line assumption</small></span>${editable?`<button class="btn btn-sm" data-open-edge="${edge.id}">Edit</button>`:''}</div>`;}).join('');}
  function facilityPanel(node){const p=data.profiles[node.type];
    if(node.type==='foundry')return `<p class="copy">${esc(p.description)}. Values below are editable simulation assumptions. Bauxite and primary smelting are outside this model.</p>
      <label class="field">Site name<input class="input input-sm" data-name value="${esc(node.name)}" maxlength="80"></label><p class="copy">Grid ${node.cellX}, ${node.cellY} · map position ${node.lat.toFixed(4)}° N, ${node.lng.toFixed(4)}° E · drag to another snapped cell.</p>
      <h3 class="panel-section">Scrap processing</h3><div class="field-grid">${field('capacity_tpd','Capacity (t/day)',node.capacity_tpd)}${field('utilisation','Planned use (%)',node.utilisation,0,100)}${field('yield_pct','Modelled metal yield (%)',node.yield_pct,0,100)}${field('process_rate','Processing (₹/input t)',node.process_rate)}${field('energy_kwh_t','Energy (kWh/input t)',node.energy_kwh_t)}${field('rent','Overhead (₹/day)',node.rent)}</div>
      <label class="field">Accepted scrap grades<small>Only matching yard grades can flow through a connection.</small></label>${gradeChecks(node.accepted_grades)}
      <h3 class="panel-section">Workforce</h3><div class="field-grid">${field('workers','Employees',node.workers,0,100000,1)}${field('skilled_share','Skilled share (%)',node.skilled_share,0,100)}</div><p class="copy">General and skilled wages are charged for the full operating day, including idle time.</p>
      <h3 class="panel-section">Material routes</h3>${edgeRows(node)}${connectionControls(node)}<p class="copy">Published activity anchors do not establish stock, sale rights, feed quality or cost advantages.</p>${gridMoveFields(node)}<button class="btn btn-sm delete" id="delete-site">Remove foundry</button>`;
    return `<p class="copy">${esc(p.description)}. Yard arrivals and stocks are finite user scenario assumptions, never taken from the factual map.</p>
      <label class="field">Site name<input class="input input-sm" data-name value="${esc(node.name)}" maxlength="80"></label><p class="copy">Grid ${node.cellX}, ${node.cellY} · map position ${node.lat.toFixed(4)}° N, ${node.lng.toFixed(4)}° E · drag to another snapped cell.</p>
      <h3 class="panel-section">Finite inventory</h3><div class="field-grid">${field('opening_stock_t','Opening sorted stock (t)',node.opening_stock_t)}${field('arrivals_t','Available raw arrivals (t/day)',node.arrivals_t,0,1000000,'any','Illustrative user assumption. Not measured city waste.')}${field('handling_capacity_tpd','Handling capacity (t/day)',node.handling_capacity_tpd)}${field('storage_capacity_t','Storage capacity (t)',node.storage_capacity_t)}</div>
      <label class="field">Sorted scrap grade<select class="select select-sm" data-select="grade">${['mixed','sorted','clean'].map(grade=>`<option value="${grade}" ${node.grade===grade?'selected':''}>${grade[0].toUpperCase()+grade.slice(1)}</option>`).join('')}</select></label>
      <div class="field-grid">${field('sorting_yield_pct','Sorting retention (%)',node.sorting_yield_pct,0,100)}${field('dispatch_capacity_tpd','Dispatch capacity (t/day)',node.dispatch_capacity_tpd)}</div>
      <h3 class="panel-section">Daily yard operations</h3><div class="field-grid">${field('purchase_rate','Scrap acquisition (₹/raw t)',node.purchase_rate,0,1000000,'any','Zero means no vendor payment is assumed; collection/loading costs are separate.')}${field('process_rate','Sorting and handling (₹/t)',node.process_rate)}${field('energy_kwh_t','Energy (kWh/t handled)',node.energy_kwh_t)}${field('rent','Overhead (₹/day)',node.rent)}${field('workers','Employees',node.workers,0,100000,1)}${field('skilled_share','Skilled share (%)',node.skilled_share,0,100)}</div>
      <h3 class="panel-section">Scrap dispatch routes</h3>${edgeRows(node)}${connectionControls(node)}<p class="copy">Transport uses the edge's straight-line map distance adjusted by the editable scenario factor. No road route is claimed.</p>${gridMoveFields(node)}<button class="btn btn-sm delete" id="delete-site">Remove scrapyard</button>`;
  }
  function gridMoveFields(node){return `<details><summary class="copy">Move by logical grid coordinates</summary><p class="copy">Cells are stable across map zoom and pan. The grid is schematic; it does not describe plant footprints.</p><div class="field-grid"><label class="field">Grid column<input class="input input-sm" data-grid-x type="number" step="1" value="${node.cellX}"></label><label class="field">Grid row<input class="input input-sm" data-grid-y type="number" step="1" value="${node.cellY}"></label></div><button class="btn btn-sm" id="apply-grid-position">Move site</button></details>`;}
  function connectionControls(node){
    if(node.type==='scrapyard'){
      const options=state.facilities.filter(other=>other.type==='foundry'&&!edgeBetween(node.id,other.id));
      return options.length?`<div class="connection-controls"><label class="field">Connect to foundry<select class="select select-sm" data-connect-target>${options.map(item=>`<option value="${item.id}">${esc(item.name)}</option>`).join('')}</select></label><button class="btn btn-sm" id="connect-site">Connect</button></div>`:'<p class="empty-copy">Place an unconnected foundry to add a route.</p>';
    }
    const options=state.facilities.filter(other=>other.type==='scrapyard'&&!edgeBetween(other.id,node.id));
    return options.length?`<div class="connection-controls"><label class="field">Connect from scrapyard<select class="select select-sm" data-connect-source>${options.map(item=>`<option value="${item.id}">${esc(item.name)}</option>`).join('')}</select></label><button class="btn btn-sm" id="connect-site">Connect</button></div>`:'<p class="empty-copy">Place an unconnected scrapyard to add a route.</p>';
  }
  function layersPanel(){return `<p class="copy">The map dots mark documented places and studies. They are not scrap quantities or rankings. Empty areas mean the available evidence has no named anchor there.</p>${[
      ['hubs','Aluminium recycling study locations','15 locality/regional anchors from an FY 2023–24 published industry map; no city tonnes'],
      ['vehicles','Vehicle-scrapping context','Six cities reported operational in December 2024; mixed materials, not aluminium inventory'],
      ['networks','Other non-ferrous activity','Hyderabad stakeholder-network evidence, June 2025'],
      ['hub_names','Place labels','Show source locality names when zoomed in'],
      ['urban','Urban composition studies','Ujjain and Bengaluru sample evidence; no city-wide aluminium tonnes'],
      ['waste','Industrial generation reports','Published site-level annual report observations; not current available stock'],
      ['heat','Industrial report heatmap','Smoothed reported industrial tonnes only; cities never supply heat weights'],
      ['names','Industrial locality labels','Label the plotted industrial report sites']
    ].map(([key,title,description])=>`<label class="layer-row"><input class="checkbox checkbox-sm" type="checkbox" data-layer="${key}" ${state.layers[key]?'checked':''}><span>${title}<small>${description}</small></span></label>`).join('')}
      <label class="field">Industrial report stream<select class="select select-sm" id="waste-stream"><option value="aluminium_scrap" ${state.waste_material==='aluminium_scrap'?'selected':''}>Aluminium process scrap</option><option value="aluminium_dross" ${state.waste_material==='aluminium_dross'?'selected':''}>Dross · specialist recovery residue</option></select></label>
      <h3 class="panel-section">Find named scrap-context evidence</h3><label class="field">Locality or state<input id="hub-search" class="input input-sm" placeholder="For example, Bengaluru or Uttarakhand"></label><div id="hub-matches"></div>
      <p class="copy">Search returns the evidence and source for that named place. A locality anchor does not establish collection quantity, available scrap, road distance or a cost multiplier.</p><a href="?view=evidence" target="_self">Open reports, study scope and source files</a>`;}
  function scenarioPanel(){return `<p class="copy">Illustrative user inputs for one operating day. Published city context never fills in arrivals, supply or cost automatically.</p>${field('wage','General wage (₹/worker-day)',state.assumptions.wage)}${field('skilled_wage','Skilled wage (₹/worker-day)',state.assumptions.skilled_wage)}${field('power_rate','Electricity (₹/kWh)',state.assumptions.power_rate)}${field('haul_rate','Haulage (₹/tonne-km)',state.assumptions.haul_rate)}${field('distance_factor','Straight-line distance adjustment',state.assumptions.distance_factor,1,3,.05)}${field('collection_rate','Scrap loading / collection (₹/t)',state.assumptions.collection_rate)}
      <p class="copy">The distance adjustment is an illustrative road-detour assumption, not a road-network calculation. Site-specific labour availability, land, permits and power reliability are not calibrated in this first simulator.</p><h3 class="panel-section">Scenario sites</h3>${state.facilities.map(node=>`<div class="facility-item"><span>${esc(node.name)}<small>${node.type==='foundry'?'Aluminium foundry':'Scrapyard'}</small></span><button class="btn btn-sm" data-edit="${node.id}">Edit</button></div>`).join('')||'<p class="empty-copy">Place a foundry or scrapyard to start.</p>'}<button id="reset" class="btn btn-sm delete" style="margin-top:14px">Clear placed sites</button>`;}
  function resultsPanel(){if(!result)return '<p class="empty-copy">Run a connected scenario to see costs and material balances.</p>';return `<p class="copy">${esc(result.period)} · illustrative consolidated operating cost. Internal transfers are counted once. Capital, tax and financing are excluded.</p><div class="result-cost">${money(result.total_rupees)}</div>${result.warnings.map(message=>`<p class="copy">${esc(message)}</p>`).join('')}${result.nodes.map(node=>`<div class="report-row"><strong>${esc(node.name)} · ${money(node.cost_rupees)}</strong><small>${node.type==='foundry'?`${num(node.input_tonnes)} t compatible scrap in · ${num(node.output_tonnes)} t modelled metal output · ${num(node.process_loss_tonnes)} t process loss`:`${num(node.handled_tonnes)} t handled · ${num(node.dispatched_tonnes)} t dispatched · ${num(node.stock_tonnes)} t closing stock`}<br>${node.workers} employees (${node.skilled_workers} skilled)</small></div>`).join('')}
      <h3 class="panel-section">Network shipments</h3>${result.edge_flows.map(flow=>`<div class="ledger-row"><strong>${esc(state.facilities.find(node=>node.id===flow.scrapyard_id)?.name||flow.scrapyard_id)} → ${esc(state.facilities.find(node=>node.id===flow.foundry_id)?.name||flow.foundry_id)}</strong><p>${num(flow.tonnes)} t ${esc(flow.grade)} scrap · ${num(flow.adjusted_distance_km)} adjusted km · ${money(flow.transport_cost_rupees)}</p></div>`).join('')||'<p class="empty-copy">No compatible scrap was dispatched on a connection.</p>'}
      <h3 class="panel-section">Material balance</h3><p class="copy">Opening plus accepted sorted arrivals ${num(result.mass_balance.yard_opening_plus_accepted_sorted_arrivals_t)} t = dispatched ${num(result.mass_balance.yard_dispatched_plus_closing_t)} t (shipments + closing stock). Foundry input ${num(result.mass_balance.foundry_scrap_input_t)} t = modelled metal ${num(result.mass_balance.modelled_metal_output_t)} t + process loss ${num(result.mass_balance.foundry_process_loss_t)} t.</p>
      ${result.yard_balances.map(balance=>`<div class="ledger-row"><strong>${esc(state.facilities.find(node=>node.id===balance.node_id)?.name||balance.node_id)} inventory</strong><p>${num(balance.opening_stock_t)} t opening + ${num(balance.available_arrivals_t-balance.uncollected_t)} t collected − ${num(balance.sorting_loss_t)} t sorting loss − ${num(balance.storage_overflow_t)} t overflow − ${num(balance.dispatched_t)} t sent = ${num(balance.closing_stock_t)} t closing</p></div>`).join('')}
      <h3 class="panel-section">Daily event ledger</h3>${result.ledger.map(event=>`<div class="ledger-row"><strong>${esc(event.node_name)} · ${esc(event.stage)} · ${money(event.cost_rupees)}</strong><p>${esc(event.detail)}</p></div>`).join('')}<p class="copy">${esc(result.note)}</p><button class="btn btn-sm" id="download">Download scenario and run JSON</button>`;}
  function migrationPanel(){const pending=state.migration.pending.map(id=>state.migration.archive.find(item=>item.id===id)).filter(Boolean);return `<p class="copy">This browser held a scene from the earlier facility model. Scrap plants were carried forward as foundries. Retired facility records are preserved in a recovery archive; choose what each should mean in the scrap-only simulator.</p><button class="btn btn-sm" id="download-legacy">Download full legacy recovery JSON</button>${pending.map(item=>`<div class="report-row"><strong>${esc(item.name)} · ${esc(item.type)}</strong><small>${Number(item.lat||0).toFixed(4)}° N, ${Number(item.lng||0).toFixed(4)}° E · original settings remain in the recovery file.</small><div class="connection-controls"><button class="btn btn-sm" data-convert="${esc(item.id)}">Convert to ${item.type==='supplier'||item.type==='warehouse'?'scrapyard':'foundry'}</button><button class="btn btn-sm delete" data-archive="${esc(item.id)}">Keep archived</button></div></div>`).join('')||'<p class="empty-copy">All retired records have been reviewed. The original recovery copy remains downloadable.</p>'}<p class="copy">Keeping a record archived removes it from the playable scene but does not delete it from the recovery copy.</p>`;}
  function connectionPanel(){const edge=state.edges.find(item=>item.id===selectedEdge);if(!edge)return '<p class="empty-copy">Choose a connection line to edit it.</p>';const source=state.facilities.find(node=>node.id===edge.fromNodeId),target=state.facilities.find(node=>node.id===edge.toNodeId);return `<p class="copy">Scrapyard output → foundry input. This connection can move only finite, grade-compatible material.</p><p class="copy">${esc(source?.name||'Scrapyard')} → ${esc(target?.name||'Foundry')}</p>${field('capacity_tpd','Maximum shipment (t/day)',edge.capacity_tpd)}${field('distance_km','Straight-line transport distance (km)',edge.distance_km,0,50000,'any','Map-derived distances update when connected sites move. Manually entered distances remain fixed; no road route is claimed.')}<label class="field">Distance basis<input class="input input-sm" data-edge-basis value="${esc(edge.distance_basis)}" maxlength="100"></label><button class="btn btn-sm delete" id="remove-edge">Remove connection</button>`;}
  function showPanel(which){if(which==='layers'&&!evidenceRevealed)return;panel=which;$('#panel').hidden=false;const titles={layers:'Published evidence',scenario:'Scenario assumptions',facility:'Site properties',results:'Daily cost breakdown',migration:'Review recovered sites',connection:'Connection properties'};$('#panel-title').textContent=titles[which]||'Scenario';const node=state.facilities.find(item=>item.id===selected);if(which==='facility'&&!node){$('#panel').hidden=true;return;}if(which==='results')$('#playback').hidden=true;
    $('#panel-content').innerHTML=which==='layers'?layersPanel():which==='scenario'?scenarioPanel():which==='facility'?facilityPanel(node):which==='results'?resultsPanel():which==='migration'?migrationPanel():connectionPanel();
    for(const input of root.querySelectorAll('[data-field]'))input.onchange=()=>{if(!input.checkValidity()){input.reportValidity();return;}const key=input.dataset.field;if(which==='scenario'){state.assumptions[key]=Number(input.value);state.provenance.assumptions[key]=editedProvenance();}else if(which==='connection'){const edge=state.edges.find(item=>item.id===selectedEdge);if(edge){edge[key]=Number(input.value);edge.provenance[key]=editedProvenance();if(key==='distance_km')edge.distance_basis='User-entered straight-line distance assumption';}}else if(which==='facility'&&node){node[key]=Number(input.value);node.provenance.properties[key]=editedProvenance();}invalidate();};
    for(const checkbox of root.querySelectorAll('[data-grade]'))checkbox.onchange=()=>{const grades=[...root.querySelectorAll('[data-grade]:checked')].map(item=>item.dataset.grade);if(!grades.length){checkbox.checked=true;return toast('A foundry must accept at least one scrap grade.');}node.accepted_grades=grades;node.provenance.properties.accepted_grades=editedProvenance();invalidate();};
    for(const input of root.querySelectorAll('[data-layer]'))input.onchange=()=>{const key=input.dataset.layer;state.layers[key]=input.checked;if(key==='hub_names'&&input.checked&&!['hubs','vehicles','networks'].some(k=>state.layers[k]))state.layers.hubs=true;if(key==='names'&&input.checked)state.layers.waste=true;if(key==='waste'&&!input.checked)state.layers.names=false;drawEvidence();save();if(key==='hub_names'&&input.checked)toast('Place names appear when the map is zoomed in. Use Find a place to jump to a source label.');if(['names','waste','urban','hub_names'].includes(key))showPanel('layers');};
    if($('#hub-search')){$('#hub-search').oninput=renderHubMatches;renderHubMatches();}
    if($('#waste-stream'))$('#waste-stream').onchange=event=>{state.waste_material=event.target.value;drawEvidence();save();};
    if($('[data-name]'))$('[data-name]').onchange=event=>{node.name=event.target.value||data.profiles[node.type].label;invalidate();syncMarkers();};
    if($('[data-select="grade"]'))$('[data-select="grade"]').onchange=event=>{node.grade=event.target.value;node.provenance.properties.grade=editedProvenance();invalidate();};
    for(const button of root.querySelectorAll('[data-edit]'))button.onclick=()=>{selected=button.dataset.edit;showPanel('facility');syncMarkers();};
    for(const button of root.querySelectorAll('[data-open-edge]'))button.onclick=()=>{selectedEdge=button.dataset.openEdge;showPanel('connection');};
    if($('#connect-site'))$('#connect-site').onclick=()=>{const yard=node.type==='scrapyard'?node:state.facilities.find(item=>item.id===$('[data-connect-source]')?.value);const foundry=node.type==='foundry'?node:state.facilities.find(item=>item.id===$('[data-connect-target]')?.value);if(yard&&foundry)addEdge(yard,foundry);};
    for(const button of root.querySelectorAll('[data-context-id]'))button.onclick=()=>focusContext(button.dataset.contextId);
    if(which==='facility'&&$('#delete-site'))$('#delete-site').onclick=()=>{state.facilities=state.facilities.filter(item=>item.id!==node.id);state.edges=state.edges.filter(edge=>edge.fromNodeId!==node.id&&edge.toNodeId!==node.id);selected=null;invalidate();syncMarkers();closePanel();};
    if(which==='facility'&&$('#apply-grid-position'))$('#apply-grid-position').onclick=()=>{const cellX=Number($('[data-grid-x]').value),cellY=Number($('[data-grid-y]').value),cell={cellX,cellY};if(!Number.isInteger(cellX)||!Number.isInteger(cellY))return toast('Grid coordinates must be whole numbers.');if(!legalCell(cell,node.id))return toast('That grid cell is occupied or outside the India outline.');const ll=latLngFor(cellX,cellY);node.cellX=cellX;node.cellY=cellY;node.lat=ll.lat;node.lng=ll.lng;refreshDerivedDistances(state.facilities,state.edges,node.id);invalidate();syncMarkers();showPanel('facility');};
    if($('#remove-edge'))$('#remove-edge').onclick=()=>{state.edges=state.edges.filter(edge=>edge.id!==selectedEdge);selectedEdge=null;invalidate();syncMarkers();showPanel('facility');};
    if($('#reset'))$('#reset').onclick=()=>{state.facilities=[];state.edges=[];selected=null;invalidate();syncMarkers();showPanel('scenario');};
    if($('#download'))$('#download').onclick=()=>downloadJSON('aluminium-foundry-simulation.json',{scenario:scenarioForRun(),result});
    if($('#download-legacy'))$('#download-legacy').onclick=()=>downloadJSON('foundry-legacy-recovery.json',state.migration);
    for(const button of root.querySelectorAll('[data-convert]'))button.onclick=()=>resolveLegacy(button.dataset.convert,'convert');
    for(const button of root.querySelectorAll('[data-archive]'))button.onclick=()=>resolveLegacy(button.dataset.archive,'archive');
    if($('[data-edge-basis]'))$('[data-edge-basis]').onchange=event=>{const edge=state.edges.find(item=>item.id===selectedEdge);if(edge){edge.distance_basis=event.target.value;invalidate();}};
  }
  function downloadJSON(filename,object){const blob=new Blob([JSON.stringify(object,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=filename;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
  function closePanel(){panel=null;$('#panel').hidden=true;selected=null;syncMarkers();}
  $('#close-panel').onclick=closePanel;
  for(const control of root.querySelectorAll('[data-panel]'))control.onclick=()=>panel===control.dataset.panel?closePanel():showPanel(control.dataset.panel);
  root.onkeydown=event=>{if(event.key==='Escape'){choose(null);closePanel();}};

  function resolveLegacy(id,action){const record=state.migration.archive.find(item=>item.id===id);if(!record)return;if(action==='convert'){
      const original=record.original||{},type=(record.sourceType==='supplier'||record.sourceType==='warehouse')?'scrapyard':'foundry',ll={lat:Number(original.lat)||20.5937,lng:Number(original.lng)||78.9629};
      const snap=nearestCell(ll);let cell=snap.valid?{cellX:snap.cellX,cellY:snap.cellY}:cellFor(ll);while(occupied(cell)){cell={cellX:cell.cellX+1,cellY:cell.cellY};}
      if(type==='foundry'&&fitNodeTypeCount('foundry')>=50)return toast('The 50-foundry limit is reached. Keep this record archived or remove a foundry first.');
      const node=createNode(type,cell,`${original.name||record.name} · converted`);for(const key of ['workers','skilled_share','energy_kwh_t','process_rate','rent'])if(original[key]!==undefined){node[key]=original[key];node.provenance.properties[key]=provenanceEntry('scenario_assumption',"Carried from the user's earlier saved scenario");}
      if(type==='foundry')for(const [target,source] of [['capacity_tpd','capacity'],['utilisation','utilisation'],['yield_pct','yield_pct']])if(original[source]!==undefined){node[target]=original[source];node.provenance.properties[target]=provenanceEntry('scenario_assumption',"Carried from the user's earlier saved scenario");}
      if(type==='scrapyard'){node.arrivals_t=0;node.provenance.properties.arrivals_t=provenanceEntry('scenario_assumption','Explicit conversion starts with no assumed scrap inventory');}
      record.status=`explicitly_converted_to_${type}`;record.convertedNodeId=node.id;
    } else record.status='kept_in_recovery_archive';
    state.migration.pending=state.migration.pending.filter(item=>item!==id);invalidate();syncMarkers();showPanel('migration');
  }
  $('#migration-tool').onclick=()=>showPanel('migration');

  function setEvidenceRevealed(visible){
    const changed=evidenceRevealed!==visible;
    evidenceRevealed=visible;
    clearTimeout(evidenceRevealTimer);
    root.classList.remove('evidence-revealing');
    for(const control of root.querySelectorAll('[data-after-run]'))control.hidden=!visible;
    $('#context-legend').hidden=!visible||state.geography===false;
    if(!visible&&panel==='layers'){panel=null;$('#panel').hidden=true;}
    drawEvidence();
    if(visible&&changed){
      root.classList.add('evidence-revealing');
      evidenceRevealTimer=setTimeout(()=>root.classList.remove('evidence-revealing'),720);
    }
  }
  const wasteRows=()=>data.waste.filter(row=>row.material===(state.waste_material||'aluminium_scrap'));
  const Heat=L.Layer.extend({onAdd(mapInstance){this.canvas=L.DomUtil.create('canvas','heat-canvas',evidencePane);this.map=mapInstance;mapInstance.on('moveend zoomend resize',this.redraw,this);this.redraw();},onRemove(mapInstance){mapInstance.off('moveend zoomend resize',this.redraw,this);this.canvas.remove();},redraw(){const size=this.map.getSize();this.canvas.width=size.x;this.canvas.height=size.y;L.DomUtil.setPosition(this.canvas,this.map.containerPointToLayerPoint([0,0]));const ctx=this.canvas.getContext('2d'),max=Math.max(1,...wasteRows().map(row=>row.quantity_tonnes));for(const row of wasteRows()){if(!row.quantity_tonnes)continue;const point=this.map.latLngToContainerPoint([row.latitude,row.longitude]),weight=Math.sqrt(row.quantity_tonnes/max),radius=25+50*weight,gradient=ctx.createRadialGradient(point.x,point.y,0,point.x,point.y,radius);gradient.addColorStop(0,`rgba(213,89,29,${.18+.45*weight})`);gradient.addColorStop(.55,`rgba(224,165,33,${.1+.25*weight})`);gradient.addColorStop(1,'rgba(0,105,92,0)');ctx.fillStyle=gradient;ctx.fillRect(point.x-radius,point.y-radius,2*radius,2*radius);}}});
  const heat=new Heat(),contextLayer={aluminium_recycling_cluster:'hubs',vehicle_scrapping:'vehicles',nonferrous_network:'networks'};
  const kindLabel={aluminium_recycling_cluster:'Aluminium recycling study location',vehicle_scrapping:'Vehicle-scrapping context · mixed materials',nonferrous_network:'Non-ferrous stakeholder network'};
  const savedSource=url=>`?view=evidence&source=${encodeURIComponent(url.split('#page=')[0])}`;
  function urbanContext(name){return state.layers.urban?data.urban.find(study=>study.place===name):null;}
  function urbanMerged(study){return data.scrap_context.places.some(place=>place.name===study.place&&contextMarkers.has(place.id));}
  function urbanPopup(study){return `<strong>${esc(study.place)} · urban composition sample</strong><p>${esc(study.finding)}</p><p>${esc(study.scope)}<br>${esc(study.published)}</p><p>${esc(study.availability)}</p><p>${esc(study.coordinate_note)}</p><a href="${esc(savedSource(study.source_url))}" target="_blank" rel="noopener">Saved urban study</a>`;}
  function contextPopup(row,observations){const sources=data.scrap_context.sources;return `<strong>${esc(row.name)}</strong><p>Documented activity location · available aluminium stock and local scrap tonnage unknown</p>${observations.map(observation=>{const source=sources[observation.source_id],url=source.url+(source.page?`#page=${source.page}`:'');return `<p><b>${esc(kindLabel[observation.kind])}</b><br>${esc(source.period)}<br>${esc(source.publisher)}<br>Source place label: ${esc(observation.source_label)}<br><a href="${esc(savedSource(source.url))}" target="_blank" rel="noopener">Saved source${source.page?` · PDF p. ${source.page}`:''}</a></p>`;}).join('')}<p>${esc(row.geographic_scope)}</p>${row.geonames_id?`<p><a href="${esc(savedSource(`https://www.geonames.org/${row.geonames_id}`))}" target="_blank" rel="noopener">Approximate GeoNames locality anchor</a> · CC BY 4.0</p>`:''}<p>These observations do not establish local scrap generation, stock, price, sale rights, collection cost or a comparative supply ranking.</p>${urbanContext(row.name)?`<hr>${urbanPopup(urbanContext(row.name))}`:""}`;}
  function contextColour(observations){if(observations.some(row=>row.kind==='aluminium_recycling_cluster'))return '#315d8d';if(observations.some(row=>row.kind==='vehicle_scrapping'))return '#666376';return '#6a7544';}
  function renderHubMatches(){const query=$('#hub-search')?.value.trim().toLocaleLowerCase()||'',target=$('#hub-matches');if(!target)return;if(!query){target.innerHTML='<p class="copy">Search a cited city or region to zoom to its map marker and open its source record.</p>';return;}const rows=[...data.scrap_context.places,...data.scrap_context.regions],matches=rows.filter(row=>`${row.name} ${row.state}`.toLocaleLowerCase().includes(query));target.innerHTML=matches.length?matches.map(row=>`<button class="btn btn-sm hub-result" data-context-id="${esc(row.id)}">${esc(row.name)} · ${esc(row.state)}</button>`).join(''):'<p class="copy">No reviewed locality anchor matches. That means unknown coverage, not zero waste.</p>';for(const button of target.querySelectorAll('[data-context-id]'))button.onclick=()=>focusContext(button.dataset.contextId);}
  function focusContext(id){const row=[...data.scrap_context.places,...data.scrap_context.regions].find(item=>item.id===id);if(!row)return;if(state.geography===false)setGeography(true);for(const evidence of row.evidence)state.layers[contextLayer[evidence.kind]]=true;state.layers.hub_names=true;drawEvidence();save();panel=null;$('#panel').hidden=true;const marker=contextMarkers.get(row.id);if(marker?.getLatLng){map.setView(marker.getLatLng(),7);setTimeout(()=>contextMarkers.get(row.id)?.openPopup(),180);}else if(marker?.getBounds){map.fitBounds(marker.getBounds(),{padding:[50,80]});setTimeout(()=>contextMarkers.get(row.id)?.eachLayer(layer=>layer.openPopup()),180);}}
  function drawScrapContext(){contextMarkers.clear();if(state.geography===false)return;for(const row of data.scrap_context.places){const observations=row.evidence.filter(item=>state.layers[contextLayer[item.kind]]);if(!observations.length)continue;const colourValue=contextColour(observations),className=observations.some(item=>item.kind==='aluminium_recycling_cluster')?'cluster':observations.some(item=>item.kind==='vehicle_scrapping')?'vehicle':'network',multi=observations.length>1,background=multi?'linear-gradient(120deg,#315d8d 0 49%,#666376 51% 100%)':colourValue;const marker=L.marker([row.latitude,row.longitude],{pane:'publishedEvidence',keyboard:true,title:`${row.name} · documented scrap activity context`,alt:`${row.name} · ${observations.map(item=>kindLabel[item.kind]).join(' and ')}${urbanContext(row.name)?' and urban composition study':''} evidence marker`,icon:L.divIcon({className:`scrap-context-marker ${className}${multi?' multi':''}`,html:`<span style="background:${background}"></span>${urbanContext(row.name)?'<i class="urban-evidence-badge" aria-hidden="true"></i>':''}`,iconSize:[18,18],iconAnchor:[9,9]})}).bindPopup(contextPopup(row,observations),{maxWidth:320,maxHeight:280,autoPanPaddingTopLeft:[160,105],autoPanPaddingBottomRight:[20,40]}).addTo(overlay);if(state.layers.hub_names&&map.getZoom()>=7)marker.bindTooltip(esc(row.name),{permanent:true,direction:'right',className:'study-name'});contextMarkers.set(row.id,marker);}
    for(const row of data.scrap_context.regions){const observations=row.evidence.filter(item=>state.layers[contextLayer[item.kind]]);if(!observations.length)continue;const features=data.states.features.filter(feature=>feature.properties.name===row.state);if(!features.length)continue;const layer=L.geoJSON({type:'FeatureCollection',features},{pane:'publishedEvidence',style:{color:'#315d8d',weight:2,dashArray:'5 5',fillColor:'#315d8d',fillOpacity:.035},onEachFeature:(feature,sub)=>{sub.bindPopup(contextPopup(row,observations),{maxWidth:320,maxHeight:280,autoPanPaddingTopLeft:[160,105],autoPanPaddingBottomRight:[20,40]});if(state.layers.hub_names&&map.getZoom()>=7)sub.bindTooltip(`${esc(row.name)} · state-level evidence`,{permanent:true,className:'study-name'});}}).addTo(overlay);contextMarkers.set(row.id,layer);}}
  function dot(lat,lng,fill,content,radius=7){return L.circleMarker([lat,lng],{pane:'publishedEvidence',radius,color:'#fff',weight:2,fillColor:fill,fillOpacity:.95}).bindPopup(content).addTo(overlay);}
  function drawEvidence(){overlay.clearLayers();contextMarkers.clear();if(map.hasLayer(heat))map.removeLayer(heat);if(!evidenceRevealed)return;if(state.layers.heat&&state.geography!==false)heat.addTo(map);drawScrapContext();if(state.geography===false)return;
    if(state.layers.waste||state.layers.heat)for(const row of wasteRows()){dot(row.latitude,row.longitude,'#00695c',`<strong>${esc(row.facility)}</strong><p>${esc(row.locality)}, ${esc(row.state)}<br>${esc(row.material_detail)}: <b>${num(row.quantity_tonnes)} t</b><br>FY ${esc(row.financial_year)} · annual generation</p><p>${esc(row.availability_note)}</p><p>${esc(row.coordinate_precision)}</p><a href="${esc(savedSource(row.source.url))}" target="_blank" rel="noopener">Published report · PDF p. ${row.source.page}</a>`);if(state.layers.names)L.marker([row.latitude,row.longitude],{pane:'publishedEvidence',interactive:false,icon:L.divIcon({className:'source-name',html:esc(row.locality),iconAnchor:[-12,4]})}).addTo(overlay);}
    if(state.layers.urban)for(const row of data.urban.filter(study=>!urbanMerged(study)))dot(row.latitude,row.longitude,'#7754a2',`<strong>${esc(row.place)} · urban sample study</strong><p>${esc(row.finding)}</p><p>${esc(row.scope)}<br>${esc(row.published)}</p><p>${esc(row.availability)}</p><p>${esc(row.coordinate_note)}</p><a href="${esc(savedSource(row.source_url))}" target="_blank" rel="noopener">Saved study</a>`,9).bindTooltip(`${esc(row.place)} · sample study`,{permanent:map.getZoom()>=7,direction:'left',className:'study-name'});
  }
  function haversine(a,b){const rad=value=>value*Math.PI/180,lat1=rad(a.lat),lat2=rad(b.lat),dlat=lat2-lat1,dlon=rad(b.lng-a.lng),h=Math.sin(dlat/2)**2+Math.cos(lat1)*Math.cos(lat2)*Math.sin(dlon/2)**2;return 6371.0088*2*Math.asin(Math.min(1,Math.sqrt(h)));}

  function stopMapDragOnPanel(){return false;}
  map.on('zoomend',()=>{syncMarkers();if(state.layers.hub_names||state.layers.urban)drawEvidence();});
  function setGeography(enabled){state.geography=enabled;if(enabled){root.classList.remove('plain-canvas');geography.addTo(map);}else{root.classList.add('plain-canvas');map.removeLayer(geography);}map.setGeography?.(enabled);const label=enabled?'Hide geographic map':'Show geographic map';$('#geography-toggle').setAttribute('aria-label',label);$('#geography-toggle').setAttribute('aria-pressed',String(enabled));$('#geography-toggle').title=label;$('#context-legend').hidden=!evidenceRevealed||!enabled;drawEvidence();save();}
  $('#geography-toggle').onclick=()=>setGeography(state.geography===false);

  function startPlayback(run){setEvidenceRevealed(false);$('#playback').classList.remove('is-complete');result=run;index=0;subtotal=0;running=true;paused=false;$('#playback').hidden=false;$('#run-dock').hidden=true;$('#panel').hidden=true;panel=null;$('#cost-total').textContent=money(0);$('#play-status').textContent='Running one operating day';$('#pause').hidden=false;$('#finish').hidden=false;$('#results').hidden=true;$('#pause').textContent='Pause';routes.clearLayers();for(const edge of state.edges){const yard=state.facilities.find(node=>node.id===edge.fromNodeId),foundry=state.facilities.find(node=>node.id===edge.toNodeId);if(yard&&foundry)L.polyline([[yard.lat,yard.lng],[foundry.lat,foundry.lng]],{color:'#ba7a30',weight:4,dashArray:'6 8',opacity:.9,className:'network-edge'}).addTo(routes);}revealEvent();if(result.ledger.length)timer=setInterval(revealEvent,Math.max(320,Math.min(900,15000/result.ledger.length)));}
  function revealEvent(){if(!result||paused)return;if(index>=result.ledger.length)return complete();const event=result.ledger[index++];subtotal+=event.cost_rupees;$('#cost-total').textContent=money(subtotal);$('#cost-total').classList.remove('cost-live');void $('#cost-total').offsetWidth;$('#cost-total').classList.add('cost-live');$('#run-progress').value=result.ledger.length?index/result.ledger.length*100:100;$('#current-event').textContent=`${event.node_name} · ${event.stage} +${money(event.cost_rupees)}`;for(const [id,marker] of markers){const node=state.facilities.find(item=>item.id===id);marker.setIcon(nodeIcon(node,id===event.node_id));}if(index>=result.ledger.length)complete();}
  function complete(){stopPlayback();$('#playback').classList.add('is-complete');setEvidenceRevealed(true);$('#play-status').textContent='Operating day complete';$('#cost-total').textContent=money(result.total_rupees);$('#run-progress').value=100;$('#current-event').textContent='Published scrap activity is now visible. Explore the source markers, material balances and full ledger.';$('#pause').hidden=true;$('#finish').hidden=true;$('#results').hidden=false;$('#run-subtitle').textContent=`Last day: ${money(result.total_rupees)}`;$('#run').textContent='Run again';}
  $('#run').onclick=()=>{if(running)return;const invalid=root.querySelector('input:invalid');if(invalid){invalid.reportValidity();return;}setEvidenceRevealed(false);state.requestId=crypto.randomUUID();save();$('#run').disabled=true;$('#run').textContent='Calculating…';setTriggerValue('request',{id:state.requestId,scenario:scenarioForRun()});};
  function scenarioForRun(){return {schemaVersion:3,layout:{gridPitch:GRID_PITCH,gridZoom:GRID_ZOOM,nodes:state.facilities.map(node=>{const properties={};for(const key of Object.keys(data.profiles[node.type]))if(key!=='label'&&key!=='description')properties[key]=node[key];return {id:node.id,type:node.type,name:node.name,position:{cellX:node.cellX,cellY:node.cellY},geoContext:typeof node.lat==='number'&&typeof node.lng==='number'?{latitude:node.lat,longitude:node.lng,evidencePlaceIds:node.evidencePlaceIds||[]}:null,properties,provenance:{properties:provenanceMap(Object.keys(properties),node.provenance?.properties)}};}),edges:state.edges},assumptions:state.assumptions,provenance:{assumptions:provenanceMap(Object.keys(state.assumptions),state.provenance?.assumptions)}};}
  $('#pause').onclick=()=>{paused=!paused;$('#pause').textContent=paused?'Resume':'Pause';};
  $('#finish').onclick=()=>{index=result.ledger.length;subtotal=result.total_rupees;complete();};
  $('#results').onclick=()=>showPanel('results');
  $('#minimise').onclick=()=>{$('#playback').hidden=true;if(running){stopPlayback();toast('Playback stopped. Run again to replay the same scenario.');}};
  const receive=reply=>{$('#run').disabled=false;$('#run').textContent='Run simulation';if(reply.error){toast(reply.error);return;}if(reply.run&&reply.run.id===state.requestId&&reply.run.id!==lastRun){lastRun=reply.run.id;startPlayback(reply.run.result);}};
  root._world={receive};
  const resize=new ResizeObserver(()=>map.invalidateSize());resize.observe(root);
  const lifecycle=new MutationObserver(()=>{if(!root.isConnected){clearInterval(timer);clearTimeout(noticeTimer);clearTimeout(evidenceRevealTimer);resize.disconnect();lifecycle.disconnect();map.remove();}});lifecycle.observe(document.body,{childList:true,subtree:true});

  // Saved v3 coordinates are authoritative logical cells. Old coordinates are
  // converted once using a named base zoom, independent of the current viewport.
  for(const node of state.facilities){if(!Number.isInteger(node.cellX)||!Number.isInteger(node.cellY)){const ll={lat:Number(node.lat)||20.5937,lng:Number(node.lng)||78.9629},cell=cellFor(ll);node.cellX=cell.cellX;node.cellY=cell.cellY;}const ll=latLngFor(node.cellX,node.cellY);node.lat=ll.lat;node.lng=ll.lng;}
  if(legacyCandidate){
    for(const node of legacyCandidate.facilities||[])if(node.type==='scrap'){const ll={lat:Number(node.lat)||20.5937,lng:Number(node.lng)||78.9629},snap=nearestCell(ll),cell=snap.valid?{cellX:snap.cellX,cellY:snap.cellY}:cellFor(ll),id=String(node.id||crypto.randomUUID());const migrated=createNode('foundry',cell,node.name||'Recovered aluminium foundry');for(const key of ['capacity_tpd','utilisation','workers','skilled_share','yield_pct','energy_kwh_t','process_rate','rent']){const oldKey=key==='capacity_tpd'?'capacity':key;if(node[oldKey]!==undefined){migrated[key]=node[oldKey];migrated.provenance.properties[key]=provenanceEntry('scenario_assumption','Carried from the user\'s earlier saved scenario');}}migrated.legacyId=id;state.migration.archive.push({id,sourceType:'scrap',name:node.name||id,status:'migrated_to_foundry',original:structuredClone(node)});}
    for(const node of legacyCandidate.facilities||[])if(node.type!=='scrap'){const id=String(node.id||crypto.randomUUID());state.migration.archive.push({id,sourceType:node.type||'unknown',name:node.name||id,lat:node.lat,lng:node.lng,status:'needs_review',original:structuredClone(node)});state.migration.pending.push(id);}
    state.migration.originalScene=structuredClone(legacyCandidate.facilities||[]);state.migration.originalAssumptions=structuredClone(legacyCandidate.assumptions||{});legacyCandidate=null;save();
  }
  for(const node of state.facilities)if(node.type==='foundry'&&node.accepted_grades===undefined)node.accepted_grades=['mixed','sorted','clean'];
  if(state.geography===false)setGeography(false);
  syncMarkers();drawEvidence();receive(data);
  if(state.migration.pending.length){$('#migration-tool').hidden=false;$('#migration-tool').setAttribute('aria-label',`Review ${state.migration.pending.length} recovered site${state.migration.pending.length===1?'':'s'}`);}
}
