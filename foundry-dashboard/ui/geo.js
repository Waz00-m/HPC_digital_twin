// Geographic context is separate from the camera and the logical scene grid.
function geographicDistance(a,b){const rad=value=>value*Math.PI/180,lat1=rad(a.lat),lat2=rad(b.lat),dlat=lat2-lat1,dlon=rad(b.lng-a.lng),h=Math.sin(dlat/2)**2+Math.cos(lat1)*Math.cos(lat2)*Math.sin(dlon/2)**2;return 6371.0088*2*Math.asin(Math.min(1,Math.sqrt(h)));}
function refreshDerivedDistances(nodes,edges,movedId){
  for(const edge of edges){
    if(edge.fromNodeId!==movedId&&edge.toNodeId!==movedId)continue;
    if(edge.provenance?.distance_km?.kind!=='derived_value'||edge.distance_basis!=='Map-pin straight-line distance; no road route')continue;
    const from=nodes.find(node=>node.id===edge.fromNodeId),to=nodes.find(node=>node.id===edge.toNodeId);
    if(from&&to)edge.distance_km=Number(geographicDistance(from,to).toFixed(2));
  }
}
