import {randomStream,shuffle} from './warehouse-seed.mjs';

const arrangements = [
  {name:'Twin-aisle depot', columns:2, rows:3, cells:[0,1,2,3,4]},
  {name:'Cross-dock', columns:3, rows:2, cells:[0,1,3,4,5]},
  {name:'L-shaped process floor', columns:2, rows:3, cells:[0,2,3,4,5]},
  {name:'Split storage halls', columns:3, rows:2, cells:[0,2,3,4,5]},
  {name:'Receiving court', columns:2, rows:3, cells:[0,1,2,4,5]},
  {name:'Through-flow plant', columns:3, rows:2, cells:[0,1,2,3,5]},
];
const zoneColors=[0x3e6483,0x557a6c,0x665f7b,0x7b6850,0x36677d];
const storageProfiles=[
  {lanes:[-3.16,0,3.16], aisleGap:.22, stagger:.25},
  {lanes:[-3.50,-1.16,1.16,3.50], aisleGap:.30, stagger:.44},
  {lanes:[-3.55,-1.35,1.35,3.55], aisleGap:1.84, stagger:.18},
  {lanes:[-3.28,0,3.28], aisleGap:.82, stagger:.80},
];
const capacityBands=[
  {limit:60, model:'Parts tote', kind:'Shelf tote', low:[.69,.37,.59], high:[1.02,.53,.80]},
  {limit:225, model:'Material drum', kind:'Pallet bin', low:[.83,.76,.83], high:[1.16,1.13,1.16]},
  {limit:600, model:'Bulk box', kind:'Pallet bin', low:[1.21,.76,.96], high:[1.48,.94,1.15]},
  {limit:1600, model:'Scrap skip', kind:'Floor skip', low:[1.54,.77,1.10], high:[1.84,.96,1.32]},
  {limit:3000, model:'Bunker hopper', kind:'Floor skip', low:[1.47,1.15,1.37], high:[1.88,1.54,1.65]},
];

export function industrialBinDimensions(capacityKg) {
  const index=capacityBands.findIndex(band=>capacityKg<band.limit);
  const bandIndex=index<0?capacityBands.length-1:index;
  const {limit,model,kind,low,high}=capacityBands[bandIndex];
  const minimum=capacityBands[bandIndex-1]?.limit??0;
  const fraction=Math.max(0,Math.min(1,(capacityKg-minimum)/(limit-minimum)));
  const [width,height,depth]=low.map((size,index)=>size+(high[index]-size)*fraction);
  return {width,height,depth,model,kind};
}

export function industrialLayout(bins, number) {
  const random=randomStream('industrial-layout-v2',number);
  const arrangement=arrangements[(number-1)%arrangements.length];
  const {columns,rows,cells}=arrangement;
  const cellWidth=24.6+random()*3, cellDepth=10+random()*1.4;
  const width=columns*cellWidth+17, depth=rows*cellDepth+9;
  const mirror=random()<.5?-1:1;
  const cellsByZone=shuffle(cells,random);
  const positions=new Array(bins.length);
  const zones=[];
  const fixtures=[];
  const add=(x,y,z,width,height,depth,color,angle=0)=>fixtures.push({x,y,z,width,height,depth,color,angle});

  const indices=shuffle(bins.map((bin,index)=>index),random);
  cellsByZone.forEach((cell,zone)=>{
    const x=((cell%columns)-(columns-1)/2)*cellWidth*mirror;
    const z=(Math.floor(cell/columns)-(rows-1)/2)*cellDepth;
    const color=zoneColors[zone];
    zones.push({x,z,label:'Zone '+String.fromCharCode(65+zone)});
    add(x,-.006,z,cellWidth-.72,.022,cellDepth-.92,color);
    const order=indices.slice(zone*bins.length/5,(zone+1)*bins.length/5);
    const byCapacity=(a,b)=>bins[b].capacityKg-bins[a].capacityKg;
    const totes=order.filter(index=>bins[index].capacityKg<60).sort(byCapacity);
    // Store the smaller tote above the larger one on each rack.
    const pairs=new Map();
    for(let i=0;i+1<totes.length-2;i+=2) pairs.set(totes[i],totes[i+1]);
    const upper=new Set(pairs.values());
    const {lanes,aisleGap,stagger}=storageProfiles[(number+zone*3)%storageProfiles.length];
    const floor=order.filter(index=>!upper.has(index)).sort(byCapacity);
    const step=2.34+random()*.10;
    const shift=random()*.9-.45;
    const facing=random()<.5?1:-1;
    let first=0;
    lanes.forEach((row,lane)=>{
      const laneCount=Math.ceil((floor.length-lane)/lanes.length);
      const rowBins=floor.slice(first,first+laneCount);
      first+=laneCount;
      rowBins.forEach((index,column)=>{
        const offset=(column-(laneCount-1)/2)*facing;
        const dx=offset*step+Math.sign(offset)*aisleGap*.5;
        const cx=x+dx+shift+(lane%2===0?-stagger:stagger);
        const cz=z+row+(random()-.5)*.10;
        const dimensions=industrialBinDimensions(bins[index].capacityKg);
        const {width:w,depth:d,kind,model}=dimensions;
        const lateralNudge=(random()-.5)*.06;
        const angle=(lane%2===1?Math.PI:0)+(random()-.5)*.16;
        const shelf=pairs.has(index);
        const base=shelf?.19:model==='Material drum'?.09:kind==='Pallet bin'?.18:.057;
        const position={x:cx+lateralNudge,y:base,z:cz,...dimensions,angle,zone,shelf};
        positions[index]=position;
        if(shelf) {
          const upperIndex=pairs.get(index);
          const upperSize=industrialBinDimensions(bins[upperIndex].capacityKg);
          positions[upperIndex]={...position,...upperSize,y:1.20};
          add(position.x,.15,cz,w+.29,.075,d+.28,0x283f55,angle);
          add(position.x,1.15,cz,w+.29,.075,d+.28,0x3d5b73,angle);
          for(const side of [-1,1]) {
            const off=(w/2+.11)*side;
            add(position.x+Math.cos(angle)*off,.72,cz-Math.sin(angle)*off,.075,1.43,d+.24,0x7292ac,angle);
          }
        } else if(kind==='Pallet bin') {
          add(position.x,base*.50,cz,w+.16,base,d+.16,0x806a58,angle);
        }
      });
      // Mark the ends of each storage row, leaving the lanes open.
      for(const side of [-1,1]) {
        add(x+side*(cellWidth/2-.72),.014,z+row,.58,.023,.085,0xa7bbbe);
      }
    });
  });

  const dock=Array.from({length:columns*rows},(_,index)=>index).find(cell=>!cells.includes(cell));
  const dockX=((dock%columns)-(columns-1)/2)*cellWidth*mirror;
  const dockZ=(Math.floor(dock/columns)-(rows-1)/2)*cellDepth;
  add(dockX,-.007,dockZ,cellWidth-.8,.023,cellDepth-.9,0x546777);
  const stagingRows=columns===3?2:3;
  const stagingColumns=columns===3?5:3;
  for(let row=0;row<stagingRows;row++) {
    const z=dockZ+(row-(stagingRows-1)/2)*2.61;
    for(let i=0;i<stagingColumns;i++) {
      const x=dockX+(i-(stagingColumns-1)/2)*2.37;
      add(x,.015,z,1.52,.029,1.27,0x8b7651);
      if(random()<.74) {
        const h=.28+random()*.57;
        add(x,h*.5+.09,z,1.11,h,.89,0xb09167);
        add(x,.09,z,1.31,.15,1.03,0x6e5746);
      }
    }
  }
  for(const side of [-1,1]) {
    const postZ=dockZ+side*(cellDepth*.41);
    for(const postX of [dockX-cellWidth*.41,dockX+cellWidth*.41]) {
      add(postX,.94,postZ,.30,1.85,.30,0x6b91a9);
      add(postX,.27,postZ,.42,.48,.42,0xeab54e);
    }
  }
  zones.push({x:dockX,z:dockZ,label:'Receiving'});

  const routes=[-1,1].map((side,index)=>{
    const outer=side*(width/2-1.48), inner=side*(width/2-4.45);
    const start=-depth/2+3.1+(random()-.5)*.5, end=depth/2-3.2+(random()-.5)*.5;
    const dropZ=depth*(index===0?.23:-.23)+(random()-.5)*2.2;
    const pickupZ=depth*(index===0?-.24:.24);
    const deliveryX=inner-side*1.75;
    // The work points are small marked bays outside the bin rows.
    add(deliveryX,.067,dropZ,1.30,.10,1.50,0x544942);
    // Open bins take the animated transfer load, so it remains visible above the lip.
    for(const edge of [-1,1]) {
      add(deliveryX+edge*.60,.25,dropZ,.125,.39,1.45,0xb18950);
      add(deliveryX,.25,dropZ+edge*.69,1.20,.39,.12,0xb18950);
      add(deliveryX+edge*.60,.45,dropZ,.15,.08,1.49,0xe9b755);
      add(deliveryX,.45,dropZ+edge*.69,1.19,.08,.15,0xe9b755);
    }
    add((outer+inner)/2,-.004,0,4.9,.018,depth-1.9,0x3e5263);
    for(let z=-depth/2+2;z<depth/2-1;z+=2) {
      add((outer+inner)/2,.021,z,.095,.026,1.02,0xe0b765);
    }
    // Path order gives the forklift space to turn and face its work at both stops.
    const points=index===0?
      [{x:outer,z:start},{x:outer,z:pickupZ-2},{x:outer,z:pickupZ},{x:outer,z:end},
        {x:inner,z:end},{x:inner,z:dropZ},{x:inner,z:start}] :
      [{x:outer,z:end},{x:outer,z:pickupZ+2},{x:outer,z:pickupZ},{x:outer,z:start},
        {x:inner,z:start},{x:inner,z:dropZ},{x:inner,z:end}];
    return {points,pickupIndex:2,dropIndex:5,pickupHeading:index===0?0:Math.PI,
      dropHeading:-side*Math.PI/2, delivery:{x:deliveryX,z:dropZ}};
  });
  return {positions, width, depth, zones, routes, fixtures, dock:{x:dockX,z:dockZ}, summary:arrangement.name};
}
