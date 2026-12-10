
import {binCount,binId,projectBins,sourceWarehouse,warehouseMapping} from './public/warehouse-seed.mjs';

export const presets=['steady','surge','delay'];
const days=7;
const dayMs=24*60*60*1000;
const physicalSources=new Set(['udp-python','mqtt-python']);
const products=[
  ['Fasteners',['Hex bolt','Lock nut','Machine screw','Retaining clip'],12],
  ['Mechanical parts',['Bearing','Shaft collar','Gear','Coupling'],65],
  ['Automotive parts',['Mounting bracket','Hose clamp','Brake clip','Sensor housing'],36],
  ['Electronics',['Terminal block','Relay','Connector','Fuse holder'],4],
];
function noise(...parts) {
  let value=0x811c9dc5;
  for(const part of parts) value=Math.imul(value^part,0x01000193);
  value=Math.imul(value^(value>>>16),0x45d9f3b);
  return ((value^(value>>>16))>>>0)/4294967296;
}
function product(index) {
  const family=index%4, variant=Math.floor(index/4), part=variant%4;
  const [category,names,mass]=products[family];
  const a=4+Math.floor(variant/4)%37, b=6+2*(Math.floor(variant/148)%29), grade=Math.floor(variant/4292);
  const types=[['zinc steel','stainless steel'],['carbon steel','bronze'],['steel','aluminium'],['tin plated','gold plated']];
  const spec=family===3?a+' pins · '+b+' V · '+types[family][grade]:
    a+' × '+b+' mm · '+types[family][grade];
  return {id:'SB-'+String(index+1).padStart(5,'0'),name:names[part]+' '+spec,category,unit:'pieces',grams:mass+a+part*2};
}
export function assignments(source,count) {
  const models=new Map(source.map(bin=>[bin.id,bin]));
  return Array.from({length:count},(_,site)=>warehouseAssignments(models,site+1));
}
function warehouseAssignments(models,number) {
  return warehouseMapping(number).map(({id,sourceId},index)=>{
    const sku=product(index<12?index:12+(number-1)*128+(index-12)%128);
    const bin=models.get(sourceId);
    return {id,sourceId,sku,capacityKg:bin.capacityKg,max:Math.floor(bin.capacityKg*1000/sku.grams)};
  });
}
function startState(source,model) {
  return {hour:0,transit:[],ledger:[],sites:model.map((bins,site)=>{
    const readings=projectBins(source,site+1);
    return {
      stock:bins.map((bin,index)=>readings[index].hasReading
        ?Math.max(0,Math.min(bin.max,Math.floor(readings[index].weightKg*1000/bin.sku.grams))):null),
      queue:[], metrics:Array.from({length:days+1},()=>null),
    };
  })};
}
const speeds=['Fast handling','Standard handling','Slow handling'];
const jobsPerHour=[6,4,2];
function record(state,type,site,index,quantity) {
  if(quantity>0) state.ledger.push({id:[state.hour,type,site+1,index+1].join('/'),type,site:site+1,bin:binId(index),quantity});
}
export function advanceInventory(state,model,preset='steady') {
  const hour=++state.hour, day=Math.floor((hour-1)/24);
  const pending=[];
  for(const order of state.transit) {
    if(order.arrival>hour) {pending.push(order);continue;}
    const site=state.sites[order.site], bin=model[order.site][order.index];
    const received=Math.min(order.quantity,bin.max-site.stock[order.index]);
    site.stock[order.index]+=received;
    record(state,'receipt',order.site,order.index,received);
    if(received<order.quantity) pending.push({...order,quantity:order.quantity-received,arrival:hour+1});
  }
  state.transit=pending;
  const waiting=new Set(pending.map(order=>order.site*binCount+order.index));
  for(const [siteIndex,site] of state.sites.entries()) {
    const bins=model[siteIndex], slot=day%site.metrics.length;
    const stats=site.metrics[slot]?.day===day?site.metrics[slot]:
      (site.metrics[slot]={day,issued:Array(binCount).fill(0),unmet:Array(binCount).fill(0),jobs:0,waits:Array(25).fill(0)});
    for(let index=0;index<binCount;index++) {
      if(site.stock[index]===null) continue;
      const bin=bins[index], activity=noise(siteIndex,index,49);
      const probability=(activity<.22?.005:activity>.76?.090:.023)*(hour%24<7?.45:1)*(preset==='surge'?1.9:1);
      if(noise(siteIndex,index,hour,29)>=probability) continue;
      const quantity=Math.max(1,Math.ceil(bin.max*(.02+.095*noise(siteIndex,index,hour,91))));
      site.queue.push({index,quantity,hour});
    }
    const capacity=jobsPerHour[siteIndex%3];
    const processed=site.queue.splice(0,capacity);
    for(const job of processed) {
      const filled=Math.min(site.stock[job.index],job.quantity);
      site.stock[job.index]-=filled;
      stats.issued[job.index]+=filled;
      stats.unmet[job.index]+=job.quantity-filled;
      stats.jobs++;
      stats.waits[Math.min(24,hour-job.hour)]++;
      record(state,'pick-'+job.hour,siteIndex,job.index,filled);
    }
    // Mark orders beyond the simulated service window as unmet and bound the queue.
    while(site.queue.length && (site.queue[0].hour<=hour-24||site.queue.length>500)) {
      const job=site.queue.shift();
      stats.unmet[job.index]+=job.quantity;
    }
    for(let index=0;index<binCount;index++) {
      const stock=site.stock[index], cap=bins[index].max, key=siteIndex*binCount+index;
      if(stock===null||stock>cap*.18||waiting.has(key)) continue;
      let quantity=Math.floor(cap*.65)-stock;
      const hub=state.sites[0];
      // The first twelve product IDs form the shared replenishment pool.
      if(siteIndex&&index<12&&hub.stock[index]!==null) {
        const reserve=Math.ceil(model[0][index].max*.25);
        const sent=Math.min(quantity,Math.max(0,hub.stock[index]-reserve));
        if(sent>0) {
          hub.stock[index]-=sent;
          state.transit.push({site:siteIndex,index,quantity:sent,arrival:hour+(preset==='delay'?12:3)});
          record(state,'dispatch-'+siteIndex,0,index,sent);
          quantity-=sent;
        }
      }
      if(quantity>0) {
        state.transit.push({site:siteIndex,index,quantity,arrival:hour+(preset==='delay'?18:6)});
        record(state,'supplier',siteIndex,index,quantity);
      }
    }
  }
  if(state.ledger.length>512) state.ledger=state.ledger.slice(-512);
}
function movement(state,model,selection) {
  const bySku=new Map();
  const siteIds=selection?[selection-1]:model.map((_,index)=>index);
  const profiles=[];
  const cutoff=Math.floor((state.hour-1)/24)-days+1;
  let coverage=0;
  for(const index of siteIds) {
    const site=state.sites[index], records=site.metrics.filter(day=>day&&day.day>=cutoff);
    const totals=Array(25).fill(0);
    let jobs=0;
    for(const day of records) {
      jobs+=day.jobs;
      day.waits.forEach((count,hour)=>{totals[hour]+=count;});
      model[index].forEach(({sku},bin)=>{
        if(!bySku.has(sku.id)) bySku.set(sku.id,{id:sku.id,name:sku.name,category:sku.category,unit:sku.unit,issued:0,unmet:0,bin:model[index][bin].id});
        const row=bySku.get(sku.id);
        row.issued+=day.issued[bin];
        row.unmet+=day.unmet[bin];
      });
    }
    const hours=Math.min(state.hour,days*24)-(state.hour>days*24?(24-state.hour%24)%24:0);
    coverage=hours;
    let cumulative=0;
    const wait=totals.findIndex(count=>(cumulative+=count)>=jobs/2);
    profiles.push({warehouse:index+1,profile:speeds[index%3],jobsPerHour:jobs/Math.max(1,hours),pending:site.queue.length,medianWaitHours:jobs?wait:null});
  }
  const sorted=[...bySku.values()].filter(row=>row.issued>0&&row.unmet===0).sort((a,b)=>b.issued-a.issued||a.id.localeCompare(b.id));
  const rank=new Map(sorted.map((row,index)=>[row.id,index]));
  const size=Math.floor(sorted.length/5);
  const classify=row=>!row?'No movement':row.unmet?'Supply constrained':!row.issued?'No movement':
    rank.get(row.id)<size?'Fast':rank.get(row.id)>=sorted.length-size?'Slow':'Standard';
  const rows=data=>data.map(row=>({...row,velocity:row.issued*24/Math.max(1,coverage)}));
  return {profiles,coverageHours:coverage,fast:rows(sorted.slice(0,Math.min(8,size))),
    slow:rows(sorted.slice(-Math.min(8,size||1)).reverse().filter(()=>size>0)),
    constrained:rows([...bySku.values()].filter(row=>row.unmet).sort((a,b)=>b.unmet-a.unmet||a.id.localeCompare(b.id)).slice(0,5)),
    classify:sku=>classify(bySku.get(sku))};
}
function inventoryBins(state,model,number,classify) {
  return model[number-1].map((bin,index)=>{
    const quantity=state.sites[number-1].stock[index];
    const weightKg=quantity===null?null:quantity*bin.sku.grams/1000;
    const percent=weightKg===null?null:weightKg/bin.capacityKg*100;
    const sku={id:bin.sku.id,name:bin.sku.name,category:bin.sku.category,unit:bin.sku.unit};
    return {id:bin.id,sku,quantity,capacityKg:bin.capacityKg,weightKg,weightPercent:percent,hasReading:quantity!==null,
      status:quantity===null?'awaiting-reading':quantity===0?'stockout':quantity<bin.max*.18?'attention':'normal',
      movement:classify(sku.id),alertThresholdPercent:18};
  });
}
export function sanitizeSource(fleet) {
  const bins=fleet.bins.filter(bin=>bin.warehouseId===sourceWarehouse).sort((a,b)=>a.id.localeCompare(b.id));
  if(bins.length!==binCount||bins.some((bin,index)=>bin.id!==binId(index)||!Number.isFinite(bin.capacityKg)||bin.capacityKg<=0)) {
    throw Error('The source warehouse configuration is unavailable.');
  }
  const startedAt=Date.parse(fleet.ingestionStartedAt);
  return bins.map(bin=>{
    const {id,capacityKg,alertThresholdPercent}=bin;
    const received=Date.parse(bin.receivedAt);
    const hasReading=bin.hasReading&&Number.isFinite(bin.weightKg)&&Number.isFinite(received)&&
      physicalSources.has(bin.source)&&(!Number.isFinite(startedAt)||received>=startedAt);
    if(!hasReading) return {id,capacityKg,alertThresholdPercent,hasReading:false,weightKg:null,
      weightPercent:null,status:'awaiting-reading',receivedAt:null};
    const {weightKg,receivedAt,status}=bin;
    return {id,capacityKg,alertThresholdPercent,hasReading,weightKg,receivedAt,
      weightPercent:weightKg/capacityKg*100,status:weightKg<0?'attention':status};
  });
}

function observe(source,series,now) {
  const day=Math.floor(now/dayMs);
  let changed=false;
  for(const bin of source) {
    const previous=series.get(bin.id);
    if(!bin.hasReading) {
      changed=series.delete(bin.id)||changed;
      continue;
    }
    const readingDay=Math.floor(Date.parse(bin.receivedAt)/dayMs);
    const drops=previous?.drops??new Map();
    for(const older of drops.keys()) if(older<=day-days) {drops.delete(older);changed=true;}
    if(previous?.receivedAt===bin.receivedAt&&previous.weightKg===bin.weightKg) continue;
    if(previous&&readingDay>day-days) {
      const decrease=Math.max(0,Math.max(0,previous.weightKg)-Math.max(0,bin.weightKg));
      if(decrease) drops.set(readingDay,(drops.get(readingDay)??0)+decrease);
    }
    series.set(bin.id,{receivedAt:bin.receivedAt,weightKg:bin.weightKg,drops});
    changed=true;
  }
  return changed;
}

function weightMovement(model,series) {
  const groups=new Map();
  for(const {sku,sourceId} of model) {
    const sample=series.get(sourceId);
    const weightKg=sample?[...sample.drops.values()].reduce((sum,weight)=>sum+weight,0):0;
    if(weightKg<=0) continue;
    const row=groups.get(sku.id)??{id:sku.id,name:sku.name,weightKg:0};
    row.weightKg+=weightKg;
    groups.set(sku.id,row);
  }
  const rows=[...groups.values()].sort((a,b)=>b.weightKg-a.weightKg||a.id.localeCompare(b.id));
  const size=Math.min(8,Math.ceil(rows.length/5));
  const fast=rows.slice(0,size);
  const slow=rows.slice(Math.max(size,rows.length-size)).reverse();
  return {fast,slow};
}

function liveBins(source,model,warehouse) {
  return projectBins(source,warehouse).map((reading,index)=>{
    const {id,weightKg,capacityKg,weightPercent,hasReading,status,receivedAt}=reading;
    const {id:skuId,name,category,unit}=model[index].sku;
    return {id,weightKg,capacityKg,weightPercent,hasReading,status,receivedAt,
      sku:{id:skuId,name,category,unit},quantity:null};
  });
}

export function createInventoryService() {
  const series=new Map();
  let revision=0;
  return {
    async read(count,warehouse,source) {
      const now=Date.now();
      if(observe(source,series,now)) revision++;
      const model=warehouseAssignments(new Map(source.map(bin=>[bin.id,bin])),warehouse||1);
      const sites=warehouse?[warehouse]:Array.from({length:count},(_,index)=>index+1);
      const profiles=sites.map(number=>({warehouse:number,profile:speeds[(number-1)%3]}));
      const received=source.filter(bin=>bin.hasReading).map(bin=>bin.receivedAt).sort();
      return {revision,profiles,...weightMovement(model,series),reportingBins:received.length,
        lastReceivedAt:received.at(-1)??null,
        measured:!warehouse||warehouse===1?source:null,
        bins:warehouse?liveBins(source,model,warehouse):null};
    },
    async preview(count,warehouse,source,preset) {
      if(!presets.includes(preset)) throw Error('Choose a scenario preset.');
      if(!source.some(bin=>bin.hasReading)) throw Error('Wait for the first Warehouse 1 reading before running a scenario.');
      const model=assignments(source,count), snapshot=startState(source,model), hours=8;
      for(let hour=0;hour<hours;hour++) advanceInventory(snapshot,model,preset);
      const stats=movement(snapshot,model,warehouse);
      const bins=inventoryBins(snapshot,model,warehouse,stats.classify);
      return {warehouseNumber:warehouse,horizonMinutes:hours*60,bins,
        eligibleBins:bins.filter(bin=>bin.hasReading).length,totalBins:binCount,
        atRiskBins:bins.filter(bin=>bin.status==='attention'||bin.status==='stockout').length,
        pendingJobs:snapshot.sites[warehouse-1].queue.length};
    },
  };
}
