/* Native MapLibre renderer with a small Leaflet-compatible scenario interface.
 * Logical cells always use Leaflet's 256-pixel Web Mercator world; camera zoom,
 * bearing and pitch never change saved cells or simulation distances.
 */
function supportsOfflineAtlas(){
  if(typeof maplibregl==='undefined'||!maplibregl.Map)return false;
  try{const canvas=document.createElement('canvas'),context=canvas.getContext('webgl2');if(!context)return false;context.getExtension('WEBGL_lose_context')?.loseContext();return true;}catch{return false;}
}
function createAtlasAPI(leaflet, root, data) {
  const gl=maplibregl, point=leaflet.point, latLng=leaflet.latLng;
  let serial=0;
  const ll=value=>latLng(value);
  const coords=value=>{const p=ll(value);return [p.lng,p.lat];};
  const esc=value=>String(value).replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  class Layer {
    addTo(target){target.addLayer(this);return this;}
    on(events,handler,context){this.events??=[];for(const event of events.split(' '))this.events.push({event,handler,context});return this;}
    emit(event,value={}){for(const item of this.events||[])if(item.event===event)item.handler.call(item.context||this,value);}
    remove(){if(this.map)this.map.removeLayer(this);return this;}
  }
  Layer.extend=definition=>class extends Layer {constructor(){super();Object.assign(this,definition);} _add(map){this.map=map;this.onAdd(map);} _remove(map){this.onRemove(map);this.map=null;}};
  class Group extends Layer {
    constructor(layers=[]){super();this.layers=new Set(layers);}
    addLayer(layer){this.layers.add(layer);if(this.map)this.map.addLayer(layer);return this;}
    clearLayers(){for(const layer of this.layers)if(this.map)this.map.removeLayer(layer);this.layers.clear();return this;}
    _add(map){this.map=map;for(const layer of this.layers)map.addLayer(layer);}
    _remove(map){for(const layer of this.layers)map.removeLayer(layer);this.map=null;}
    eachLayer(fn){this.layers.forEach(fn);return this;}
  }
  class Marker extends Layer {
    constructor(position,options={}){super();this.position=ll(position);this.options=options;this.el=document.createElement('div');this.el.className='atlas-marker';this.content=document.createElement('div');this.el.append(this.content);this.setIcon(options.icon||{className:'atlas-dot',html:''});
      if(options.title)this.el.title=options.title;
      if(options.keyboard!==false&&options.interactive!==false){this.el.tabIndex=0;this.el.setAttribute('role','button');this.el.setAttribute('aria-label',options.alt||options.title||'Map location');this.el.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();this.activate(e);}});}
      if(options.interactive===false)this.el.style.pointerEvents='none';
      this.el.addEventListener('click',e=>{e.stopPropagation();this.activate(e);});
    }
    activate(event){this.emit('click',{originalEvent:event,latlng:this.getLatLng()});if(this.popupHTML)this.openPopup();}
    setIcon(icon){this.options.icon=icon;this.content.className=icon.className||'';this.content.innerHTML=icon.html||'';const [w,h]=icon.iconSize||[18,18];this.content.style.width=w+'px';this.content.style.height=h+'px';return this;}
    _add(map){this.map=map;this.marker=new gl.Marker({element:this.el,draggable:!!this.options.draggable,anchor:'center',pitchAlignment:'viewport',rotationAlignment:'viewport',occludedOpacity:0}).setLngLat(coords(this.position)).addTo(map.gl);
      this.el.style.zIndex=this.options.pane==='publishedEvidence'?'6':this.options.zIndexOffset?'12':'10';
      if(this.options.pane==='publishedEvidence')this.el.classList.add('atlas-evidence');
      for(const event of ['dragstart','drag','dragend'])this.marker.on(event,()=>{this.position=ll(this.marker.getLngLat());this.emit(event,{target:this});});
      if(this.tooltip?.permanent)this.addLabel();return this;
    }
    _remove(){this.marker?.remove();this.label?.remove();this.popup?.remove();this.map=null;}
    getElement(){return this.el;}
    getLatLng(){return this.marker?ll(this.marker.getLngLat()):this.position;}
    setLatLng(position){this.position=ll(position);this.marker?.setLngLat(coords(this.position));this.label?.setLngLat(coords(this.position));return this;}
    bindPopup(html,options={}){this.popupHTML=html;this.popupOptions=options;if(!this.options.title){const content=document.createElement('div');content.innerHTML=html;this.el.setAttribute('aria-label',content.querySelector('strong')?.textContent||'Published map evidence');}return this;}
    openPopup(){if(!this.map)return this;this.popup?.remove();this.popup=new gl.Popup({maxWidth:(this.popupOptions?.maxWidth||320)+'px',offset:14,focusAfterOpen:true}).setLngLat(coords(this.getLatLng())).setHTML(this.popupHTML).addTo(this.map.gl);return this;}
    bindTooltip(html,options={}){this.tooltip={html,...options};if(options.permanent&&this.map)this.addLabel();return this;}
    addLabel(){this.label?.remove();const el=document.createElement('div');el.className='atlas-evidence-label '+(this.tooltip.className||'');el.innerHTML=this.tooltip.html;this.label=new gl.Marker({element:el,anchor:this.tooltip.direction==='left'?'right':'left',offset:this.tooltip.direction==='left'?[-12,0]:[12,0]}).setLngLat(coords(this.getLatLng())).addTo(this.map.gl);el.tabIndex=-1;el.setAttribute('aria-hidden','true');}
  }
  class Geometry extends Layer {
    constructor(json,options={}){super();this.json=json;this.options=options;this.id='scenario-geometry-'+(++serial);this.ids=[];this.handlers=[];}
    getBounds(){return leaflet.geoJSON(this.json).getBounds();}
    bindPopup(html,options={}){this.popupHTML=html;this.popupOptions=options;return this;}
    openPopup(){if(this.map&&this.popupHTML)new gl.Popup({maxWidth:(this.popupOptions?.maxWidth||320)+'px'}).setLngLat(coords(this.getBounds().getCenter())).setHTML(this.popupHTML).addTo(this.map.gl);return this;}
    bindTooltip(){return this;}
    eachLayer(fn){fn(this);return this;}
    _add(map){this.map=map;map.ready(()=>{if(this.map!==map||!map.layers.has(this))return;
      if(map.gl.getSource(this.id))return;map.gl.addSource(this.id,{type:'geojson',data:this.json});
      const s=this.options.style||this.options,geometry=this.json.type==='FeatureCollection'?this.json.features[0]?.geometry:this.json.type==='Feature'?this.json.geometry:this.json;
      if(geometry&&['Polygon','MultiPolygon'].includes(geometry.type)){
        const id=this.id+'-fill';map.gl.addLayer({id,type:'fill',source:this.id,paint:{'fill-color':s.fillColor||'#718d75','fill-opacity':s.fillOpacity??.1}});this.ids.push(id);
      }
      const id=this.id+'-line',paint={'line-color':s.color||'#cbd9c6','line-width':s.weight||1,'line-opacity':s.opacity??1};if(s.dashArray)paint['line-dasharray']=s.dashArray.split(/[ ,]+/).map(v=>Number(v)/3);
      map.gl.addLayer({id,type:'line',source:this.id,paint});this.ids.push(id);
      if(this.options.onEachFeature)for(const feature of this.json.features||[])this.options.onEachFeature(feature,this);
      if(this.options.interactive!==false){const click=e=>{this.emit('click',{latlng:ll(e.lngLat),originalEvent:e.originalEvent});if(this.popupHTML)new gl.Popup({maxWidth:(this.popupOptions?.maxWidth||320)+'px'}).setLngLat(e.lngLat).setHTML(this.popupHTML).addTo(map.gl);};map.gl.on('click',id,click);this.handlers.push([id,click]);}
    });}
    _remove(map){for(const [id,handler] of this.handlers)map.gl.off('click',id,handler);this.handlers=[];for(const id of this.ids)if(map.gl.getLayer(id))map.gl.removeLayer(id);if(map.gl.getSource(this.id))map.gl.removeSource(this.id);this.ids=[];this.map=null;}
  }
  class AtlasMap {
    constructor(container){
      this.layers=new Set();this.listenerRecords=[];this.labels=[];this.geometryVisible=true;this.isAtlas=true;
      const base=new URL('app/static/geography/',location.origin+'/').href;
      this.gl=new gl.Map({container,attributionControl:false,center:[80,22],zoom:3.2,pitch:30,bearing:0,minZoom:2.2,maxZoom:12,maxPitch:60,renderWorldCopies:false,style:{version:8,projection:{type:'globe'},sources:{satellite:{type:'raster',tiles:[base+'tiles/{z}/{x}/{y}.jpg'],tileSize:256,maxzoom:6}},layers:[{id:'water-background',type:'background',paint:{'background-color':'#253e49'}},{id:'satellite',type:'raster',source:'satellite',paint:{'raster-saturation':-.15,'raster-contrast':.05,'raster-fade-duration':0}}]}});
      this.gl.addControl(new gl.NavigationControl({visualizePitch:true}),'top-right');
      this.gl.addControl(new gl.AttributionControl({compact:true,customAttribution:'NASA / Reto Stöckli · Dec 2004 · Natural Earth · GeoNames · geoBoundaries / DataMeet / ECI'}),'bottom-right');
      this.attributionControl={addAttribution(){}};
      this.gl.on('load',()=>{
        this.loaded=true;
        this.gl.addSource('overview-roads',{type:'geojson',data:data.atlas.roads});
        this.gl.addLayer({id:'overview-road-casing',type:'line',source:'overview-roads',minzoom:3,paint:{'line-color':'#4b4d3e','line-width':['interpolate',['linear'],['zoom'],3,.9,7,3], 'line-opacity':.55}});
        this.gl.addLayer({id:'overview-roads',type:'line',source:'overview-roads',minzoom:3,paint:{'line-color':'#dfd8ad','line-width':['interpolate',['linear'],['zoom'],3,.35,7,1.25],'line-opacity':.8}});
        this.syncGeography();this.updateLabels();
      });
      this.gl.on('moveend',()=>this.updateLabels());
      this.gl.on('error',e=>{if(e.error?.message?.includes('WebGL')){root.querySelector('#atlas-note').textContent='3D map rendering failed. Update the local browser/GPU driver or choose the flat map fallback.';}});
      this.addControls(root);
    }
    ready(fn){if(this.loaded)fn();else this.gl.once('load',fn);}
    addLayer(layer){if(!this.layers.has(layer)){this.layers.add(layer);layer._add(this);}return this;}
    removeLayer(layer){if(this.layers.has(layer)){this.layers.delete(layer);layer._remove(this);}return this;}
    hasLayer(layer){return this.layers.has(layer);}
    createPane(name){const pane=document.createElement('div');pane.className='atlas-pane';pane.dataset.pane=name;this.gl.getContainer().append(pane);return pane;}
    on(events,handler,context){for(const event of events.split(' ')){const wrapped=e=>handler.call(context||this,{...e,latlng:e.lngLat?ll(e.lngLat):undefined});this.listenerRecords.push({event,handler,context,wrapped});this.gl.on(event,wrapped);}return this;}
    off(events,handler,context){for(const item of [...this.listenerRecords])if(events.split(' ').includes(item.event)&&handler===item.handler&&context===item.context){this.gl.off(item.event,item.wrapped);this.listenerRecords.splice(this.listenerRecords.indexOf(item),1);}return this;}
    project(position,zoom){return leaflet.CRS.EPSG3857.latLngToPoint(ll(position),zoom);}
    unproject(position,zoom){return leaflet.CRS.EPSG3857.pointToLatLng(point(position),zoom);}
    latLngToContainerPoint(position){const p=this.gl.project(coords(position));return point(p.x,p.y);}
    containerPointToLatLng(position){const p=point(position),value=this.gl.unproject([p.x,p.y]);return ll(value);}
    containerPointToLayerPoint(position){return point(position);}
    getSize(){const canvas=this.gl.getContainer();return point(canvas.clientWidth,canvas.clientHeight);}
    getCenter(){return ll(this.gl.getCenter());}
    getZoom(){return this.gl.getZoom()+1;}
    setView(center,zoom){this.gl.jumpTo({center:coords(center),zoom:zoom-1});return this;}
    fitBounds(bounds,options={}){const b=leaflet.latLngBounds(bounds);const compact=this.getSize().x<600;const tl=compact?[22,150]:(options.paddingTopLeft||options.padding||[80,80]),br=compact?[22,90]:(options.paddingBottomRight||options.padding||[80,80]);this.gl.fitBounds([coords(b.getSouthWest()),coords(b.getNorthEast())],{padding:{top:tl[1],left:tl[0],bottom:br[1],right:br[0]},maxZoom:options.maxZoom?options.maxZoom-1:5,duration:matchMedia('(prefers-reduced-motion: reduce)').matches?0:650});return this;}
    invalidateSize(){this.gl.resize();}
    remove(){this.labels.forEach(marker=>marker.remove());this.gl.remove();}
    setGeography(enabled){this.geometryVisible=enabled;this.syncGeography();this.updateLabels();}
    syncGeography(){for(const id of ['satellite','overview-roads','overview-road-casing'])if(this.gl.getLayer(id))this.gl.setLayoutProperty(id,'visibility',this.geometryVisible?'visible':'none');}
    updateLabels(){
      this.labels.forEach(marker=>marker.remove());this.labels=[];if(!this.geometryVisible)return;
      const zoom=this.gl.getZoom(),bounds=this.gl.getBounds(),occupied=[],maxLabels=zoom<4?14:zoom<5?28:55;
      for(const city of data.atlas.places){
        if(city.feature_code==='PPLX'&&zoom<9)continue;
        if(!bounds.contains([city.lng,city.lat]))continue;
        const p=this.gl.project([city.lng,city.lat]),width=Math.max(50,city.name.length*6.5),height=20;
        if(p.x<0||p.y<75||p.x>this.getSize().x-20||p.y>this.getSize().y-60)continue;
        if(occupied.some(rect=>Math.abs(p.x-rect.x)<(width+rect.width)/2+18&&Math.abs(p.y-rect.y)<height+10))continue;
        const el=document.createElement('div');el.className='atlas-place';el.textContent=city.name;el.title=city.name+' · GeoNames settlement label · not a waste quantity';
        this.labels.push(new gl.Marker({element:el,anchor:'center',occludedOpacity:0}).setLngLat([city.lng,city.lat]).addTo(this.gl));el.tabIndex=-1;el.setAttribute('role','presentation');el.setAttribute('aria-hidden','true');occupied.push({x:p.x,y:p.y,width});if(this.labels.length>=maxLabels)break;
      }
    }
    addControls(root){
      const toggle=root.querySelector('#atlas-dimension'),roads=root.querySelector('#atlas-roads'),labels=root.querySelector('#atlas-labels');
      toggle.onclick=()=>{const flat=this.gl.getPitch()>1;this.gl.easeTo({pitch:flat?0:40,bearing:0,duration:matchMedia('(prefers-reduced-motion: reduce)').matches?0:650});toggle.textContent=flat?'3D view':'Top view';toggle.setAttribute('aria-pressed',String(!flat));};
      roads.onchange=()=>this.ready(()=>{for(const id of ['overview-roads','overview-road-casing'])this.gl.setLayoutProperty(id,'visibility',roads.checked&&this.geometryVisible?'visible':'none');});
      labels.onchange=()=>{this.updateLabels();};
      const oldUpdate=this.updateLabels.bind(this);this.updateLabels=()=>{if(labels.checked)oldUpdate();else{this.labels.forEach(marker=>marker.remove());this.labels=[];}};
      const oldSync=this.syncGeography.bind(this);this.syncGeography=()=>{oldSync();if(!roads.checked)for(const id of ['overview-roads','overview-road-casing'])if(this.gl.getLayer(id))this.gl.setLayoutProperty(id,'visibility','none');};
      root.querySelector('#atlas-search').oninput=event=>{
        const query=event.target.value.trim().toLocaleLowerCase(),target=root.querySelector('#atlas-search-results');target.replaceChildren();if(query.length<2)return;
        for(const city of data.atlas.places.filter(row=>row.name.toLocaleLowerCase().includes(query)).slice(0,6)){
          const button=document.createElement('button');button.className='btn btn-sm';button.textContent=city.name;button.onclick=()=>{this.gl.flyTo({center:[city.lng,city.lat],zoom:6,pitch:35,duration:matchMedia('(prefers-reduced-motion: reduce)').matches?0:800});target.replaceChildren();};target.append(button);
        }
        if(!target.children.length)target.textContent='No settlement label in this overview.';
      };
    }
  }
  return {...leaflet,map:(container)=>new AtlasMap(container),layerGroup:layers=>new Group(layers),Layer,
    marker:(position,options)=>new Marker(position,options),divIcon:options=>options,
    polyline:(positions,options)=>new Geometry({type:'Feature',properties:{},geometry:{type:'LineString',coordinates:positions.map(coords)}},options),
    geoJSON:(json,options)=>new Geometry(json,options),
    circleMarker:(position,options)=>new Marker(position,{...options,icon:{className:'atlas-circle',iconSize:[options.radius*2,options.radius*2],html:`<span style="display:block;width:100%;height:100%;border:2px solid ${esc(options.color)};border-radius:50%;background:${esc(options.fillColor)}"></span>`}}),
    control:{zoom:()=>({addTo(){}})}
  };
}
