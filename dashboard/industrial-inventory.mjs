
import {mkdir,readFile,rename,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {binCount,binId,sourceWarehouse,warehouseCount,warehouseMapping} from './public/warehouse-seed.mjs';

export const inventoryVersion=1;
export const presets=['steady','surge','delay'];
const tickMs=8000, days=7;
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
  return Array.from({length:count},(_,site)=>warehouseMapping(site+1).map(({id,sourceId},index)=>{
    const sku=product(index<12?index:12+site*128+(index-12)%128);
    const bin=models.get(sourceId);
    return {id,sku,capacityKg:bin.capacityKg,max:Math.floor(bin.capacityKg*1000/sku.grams)};
  }));
}
function startState(source,model) {
  return {hour:0,epoch:Date.now(),source,transit:[],ledger:[],sites:model.map((bins,site)=>({
    stock:bins.map((bin,index)=>{
      const measured=source[index];
      if(site===0&&measured.hasReading) return Math.max(0,Math.min(bin.max,Math.floor(measured.weightKg*1000/bin.sku.grams)));
      if(site===0) return null;
      return Math.floor(bin.max*(.21+.46*noise(site,index,17)));
    }),
    queue:[], metrics:Array.from({length:days+1},()=>null),
  }))};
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
  return bins.map(({id,capacityKg,weightKg,weightPercent,hasReading,status,receivedAt,alertThresholdPercent})=>
    ({id,capacityKg,weightKg,weightPercent,hasReading,status,receivedAt,alertThresholdPercent}));
}
export function createInventoryService(directory) {
  const runs=new Map(), previews=new Map();
  async function save(file,state) {
    if(!file) return;
    await mkdir(directory,{recursive:true});
    await writeFile(file+'.pending',JSON.stringify(state));
    await rename(file+'.pending',file);
  }
  function load(count,source) {
    if(runs.has(count)) return runs.get(count);
    const file=directory&&join(directory,'stock-v'+inventoryVersion+'-'+count+'.json');
    const pending=(async()=>{
      if(file) {
        try {
          const state=JSON.parse(await readFile(file,'utf8'));
          return {state,model:assignments(state.source,count),file};
        } catch(error) {if(error.code!=='ENOENT') throw error;}
      }
      const model=assignments(source,count), state=startState(source,model);
      for(let hour=0;hour<days*24;hour++) advanceInventory(state,model);
      state.epoch=Date.now();
      await save(file,state);
      return {state,model,file};
    })();
    runs.set(count,pending);
    pending.catch(()=>{if(runs.get(count)===pending) runs.delete(count);});
    return pending;
  }
  async function current(count,source) {
    const run=await load(count,source);
    if(run.pending) {await run.pending;return run;}
    const expected=days*24+Math.floor((Date.now()-run.state.epoch)/tickMs);
    if(run.state.hour>=expected) return run;
    const next=structuredClone(run.state);
    while(next.hour<Math.min(expected,run.state.hour+24)) advanceInventory(next,run.model);
    run.pending=save(run.file,next).then(()=>{run.state=next;}).finally(()=>{run.pending=null;});
    await run.pending;
    return run;
  }
  return {
    async read(count,warehouse,source) {
      const {state,model}=await current(count,source);
      const {classify,...summary}=movement(state,model,warehouse);
      return {hour:state.hour,...summary,measured:!warehouse||warehouse===1?source:null,
        bins:warehouse?inventoryBins(state,model,warehouse,classify):null};
    },
    async preview(count,warehouse,source,preset) {
      if(!presets.includes(preset)) throw Error('Choose a scenario preset.');
      const {state,model}=await current(count,source);
      const key=[count,state.hour,warehouse,preset].join('/');
      if(previews.has(key)) return previews.get(key);
      const snapshot=structuredClone(state), hours=8;
      for(let hour=0;hour<hours;hour++) advanceInventory(snapshot,model,preset);
      const stats=movement(snapshot,model,warehouse);
      const bins=inventoryBins(snapshot,model,warehouse,stats.classify);
      const result={warehouseNumber:warehouse,horizonMinutes:hours*60,bins,eligibleBins:bins.filter(bin=>bin.hasReading).length,
        totalBins:binCount,atRiskBins:bins.filter(bin=>bin.status==='attention'||bin.status==='stockout').length,
        pendingJobs:snapshot.sites[warehouse-1].queue.length,startingHour:state.hour};
      if(previews.size>=32) previews.delete(previews.keys().next().value);
      previews.set(key,result);
      return result;
    },
  };
}
