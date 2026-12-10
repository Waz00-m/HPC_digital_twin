import * as T from './three.module.min.js';

function chamferedRectangle(chamfer) {
  const cut=.5-chamfer;
  return [[-.5,-cut],[-cut,-.5],[cut,-.5],[.5,-cut],[.5,cut],[cut,.5],[-cut,.5],[-.5,cut]];
}

const drumFootprint=Array.from({length:16},(_,index)=>{
  const angle=index*Math.PI/8;
  return [Math.cos(angle)*.5,Math.sin(angle)*.5];
});
const skipFootprint=[[-.50,-.26],[-.27,-.5],[.35,-.5],[.50,-.34],[.50,.34],[.35,.5],[-.27,.5],[-.50,.26]];

const binModels={
  'Parts tote':{
    color:0x378da1,
    outline:chamferedRectangle(.14),
    rings:[[0,.69,.75,.58],[.11,.73,.78,.86],[.83,.93,.95,.89],[.92,1,1,.78],[1,1,1,1],
      [1,.78,.76,.80],[.86,.77,.76,.41],[.20,.58,.64,.32]],
  },
  'Material drum':{
    color:0x798fa7,
    outline:drumFootprint,
    rings:[[0,.80,.80,.48],[.08,.96,.96,.77],[.12,.91,.91,.91],[.24,.91,.91,1],
      [.27,.99,.99,.60],[.32,.99,.99,.66],[.36,.91,.91,.91],[.64,.91,.91,1],
      [.68,.99,.99,.60],[.73,.99,.99,.66],[.76,.91,.91,.91],[.91,.91,.91,.91],
      [.94,1,1,.68],[1,1,1,1],[1,.79,.79,.76],[.94,.78,.78,.39],[.16,.74,.74,.32]],
  },
  'Bulk box':{
    color:0x788b5f,
    outline:chamferedRectangle(.065),
    rings:[[0,.88,.86,.53],[.17,.90,.90,.73],[.21,1,1,.77],[.29,.96,.96,1],[.79,.96,.96,1],
      [.84,1,1,.68],[1,1,1,1],[1,.84,.84,.83],[.88,.82,.82,.44],[.24,.75,.74,.31]],
  },
  'Scrap skip':{
    color:0xb57939,
    outline:skipFootprint,
    rings:[[0,.54,.65,.57],[.14,.59,.69,.70],[.79,.94,.96,1],[.92,1,1,.72],[1,1,1,1],
      [1,.88,.85,.94],[.83,.84,.82,.52],[.26,.44,.46,.31]],
  },
  'Bunker hopper':{
    color:0x656ba1,
    outline:chamferedRectangle(.26),
    rings:[[0,.56,.56,.52],[.12,.67,.67,.69],[.31,.56,.58,.79],[.53,.97,.96,1],[.87,.97,.96,1],
      [.92,1,1,.71],[1,1,1,1],[1,.86,.84,.91],[.84,.84,.82,.52],[.48,.37,.36,.38],[.29,.25,.27,.22]],
  },
};

function binGeometry({outline,rings}) {
  const positions=[], colors=[];
  const point=(edge,ring)=>{
    const [x,z]=outline[edge%outline.length];
    const [y,wide,deep]=rings[ring];
    return [x*wide,y-.5,z*deep];
  };
  function triangle(a,b,c,color) {
    positions.push(...a,...b,...c);
    colors.push(color,color,color,color,color,color,color,color,color);
  }
  for(let row=0;row<rings.length-1;row++) {
    for(let i=0;i<outline.length;i++) {
      const a=point(i,row), b=point(i+1,row), c=point(i,row+1), d=point(i+1,row+1);
      const shade=rings[row][3];
      triangle(a,c,d,shade);
      triangle(a,d,b,shade);
    }
  }
  const bottom=rings.length-1;
  for(let i=0;i<outline.length;i++) {
    triangle([0,rings[bottom][0]-.5,0],point(i+1,bottom),point(i,bottom),rings[bottom][3]);
    triangle([0,-.5,0],point(i,0),point(i+1,0),rings[0][3]);
  }
  const geometry=new T.BufferGeometry();
  geometry.setAttribute('position',new T.Float32BufferAttribute(positions,3));
  geometry.setAttribute('color',new T.Float32BufferAttribute(colors,3));
  geometry.computeVertexNormals();
  return geometry;
}

export function createIndustrialBinAssets(baseMaterial) {
  const material=baseMaterial.clone();
  material.vertexColors=true;
  return {
    material,
    geometries:new Map(Object.entries(binModels).map(([name,profile])=>[name,binGeometry(profile)])),
  };
}

export function buildIndustrialBins(layout,assets,batch) {
  const models=new Map(), statusPlates=[], meters=[];
  layout.forEach(({x,z,y,width,height,depth,angle,model},index)=>{
    if(!models.has(model)) models.set(model,{parts:[],indices:[]});
    const {parts,indices}=models.get(model);
    parts.push({x,y:y+height/2,z,width,height,depth,angle,color:binModels[model].color});
    indices.push(index);
    const front=depth*.41;
    statusPlates.push({
      x:x+Math.sin(angle)*front,y:y+height+.022,z:z+Math.cos(angle)*front,
      width:width*(model==='Material drum'?.38:.72),height:.044,depth:depth*.14,angle,color:0x8398a9,
    });
    meters.push({x,y:y+.08,z,width:width*.55,height:.01,depth:.04,angle,color:0x8398a9});
  });
  const rims=batch(statusPlates), gauges=batch(meters);
  const pickMeshes=[rims];
  for(const [name,{parts,indices}] of models) {
    const mesh=batch(parts,assets.geometries.get(name),assets.material);
    mesh.userData.binIndices=indices;
    pickMeshes.push(mesh);
  }
  return {rims,gauges,pickMeshes};
}
