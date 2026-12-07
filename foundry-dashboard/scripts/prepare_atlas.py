"""Preparation only: bake a bounded, attributed offline India overview.

Run with uv run --with pillow --with pyshp --with shapely scripts/prepare_atlas.py.
No network code from this script is imported by the deployed application.
"""
from pathlib import Path
import hashlib
import io
import json
import math
import urllib.request
import zipfile
from PIL import Image
import shapefile
from shapely.geometry import shape, box, mapping

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT.parent / '.runtime' / 'atlas-preparation'
OUT = ROOT / 'static' / 'geography'
NASA = 'https://assets.science.nasa.gov/content/dam/science/esd/eo/images/bmng/bmng-topography-bathymetry/december/world.topo.bathy.200412.3x21600x10800.jpg'
ROADS = 'https://naturalearth.s3.amazonaws.com/10m_cultural/ne_10m_roads.zip'

def acquire(url, name):
    path = CACHE / name
    if not path.exists():
        print('Downloading', name, flush=True)
        with urllib.request.urlopen(url, timeout=120) as response:
            path.write_bytes(response.read())
    return path

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    image_path = acquire(NASA, 'nasa-december-2004.jpg')
    Image.MAX_IMAGE_PIXELS = 250_000_000
    image = Image.open(image_path).convert('RGB')
    assert image.size == (21600, 10800), image.size
    width, height = image.size
    # Exact inverse Web Mercator at mesh vertices; 8-pixel patches keep the
    # interpolation error below an overview pixel. Never stretch lat/lon imagery
    # directly between four Mercator corners.
    files = []
    for zoom in range(7):
        n = 2 ** zoom
        for x in range(n):
            for y in range(n):
                west, east = x / n * 360 - 180, (x + 1) / n * 360 - 180
                north = math.degrees(math.atan(math.sinh(math.pi * (1 - 2*y/n))))
                south = math.degrees(math.atan(math.sinh(math.pi * (1 - 2*(y+1)/n))))
                if zoom > 4 and not (east >= 55 and west <= 110 and north >= -5 and south <= 45):
                    continue
                path = OUT / 'tiles' / str(zoom) / str(x) / f'{y}.jpg'
                if not path.exists():
                    mesh = []
                    def source(px, py):
                        gx, gy = (x + px/256)/n, (y + py/256)/n
                        latitude = math.degrees(math.atan(math.sinh(math.pi*(1-2*gy))))
                        return gx*width, (90-latitude)/180*height
                    for yy in range(0,256,8):
                        for xx in range(0,256,8):
                            ul, ll, lr, ur = source(xx,yy),source(xx,yy+8),source(xx+8,yy+8),source(xx+8,yy)
                            mesh.append(((xx,yy,xx+8,yy+8),(*ul,*ll,*lr,*ur)))
                    tile = image.transform((256,256),Image.Transform.MESH,mesh,Image.Resampling.BICUBIC)
                    path.parent.mkdir(parents=True, exist_ok=True)
                    tile.save(path, quality=86, optimize=True)
                # Keep origin inside each derived JPEG without recompressing
                # image samples. The manifest additionally binds each hash.
                raw = path.read_bytes()
                if b'impeccable:prompt\x00' not in raw:
                    origin = ('impeccable:prompt\x00Origin: NASA Blue Marble Next Generation, December 2004; '
                              'NASA Earth Observatory / Reto Stoeckli. Source: ' + NASA +
                              ' . Reprojected from equirectangular to Web Mercator and tiled by scripts/prepare_atlas.py. '
                              'Offline India overview; source resolution 2 km/pixel; historical imagery. '
                              'Educational use under NASA media usage guidelines.').encode('utf-8')
                    assert raw[:2] == b'\xff\xd8'
                    path.write_bytes(raw[:2] + b'\xff\xfe' + (len(origin)+2).to_bytes(2,'big') + origin + raw[2:])
                files.append({'path':str(path.relative_to(OUT)).replace('\\','/'),'sha256':digest(path),'bytes':path.stat().st_size})
        print('Baked zoom', zoom, flush=True)

    road_zip = acquire(ROADS, 'natural-earth-roads-5.0.0.zip')
    with zipfile.ZipFile(road_zip) as archive:
        reader = shapefile.Reader(shp=io.BytesIO(archive.read('ne_10m_roads.shp')),shx=io.BytesIO(archive.read('ne_10m_roads.shx')),dbf=io.BytesIO(archive.read('ne_10m_roads.dbf')),encoding='utf-8')
        features = []
        clip = box(67,5,99,38)
        for item in reader.iterShapeRecords(bbox=(67,5,99,38)):
            geometry = shape(item.shape.__geo_interface__).intersection(clip)
            if geometry.is_empty:
                continue
            record = item.record.as_dict()
            features.append({'type':'Feature','geometry':mapping(geometry),'properties':{k:record.get(k) for k in ['name','type','scalerank','label']}})
    (OUT/'roads.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features},separators=(',',':')),encoding='utf-8')
    city_zip = ROOT.parent / '.runtime' / 'scrap-research' / 'cities15000.zip'
    if not city_zip.exists():
        city_zip = acquire('https://download.geonames.org/export/dump/cities15000.zip','cities15000.zip')
    with zipfile.ZipFile(city_zip) as archive:
        cities = []
        for line in archive.read('cities15000.txt').decode('utf-8').splitlines():
            row = line.split('\t')
            if row[8] == 'IN':
                cities.append({'id':row[0],'name':row[1],'feature_code':row[7],'lat':float(row[4]),'lng':float(row[5]),'population':int(row[14]),'modified':row[18]})
    cities.sort(key=lambda row:row['population'],reverse=True)
    (OUT/'places.json').write_text(json.dumps(cities,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
    manifest = {
        'prepared':'2026-12-02','coverage':'India overview only','tile_size':256,'max_native_zoom':6,
        'detailed_tile_bounds':[55,-5,110,45],'global_zoom_max':4,
        'imagery':{'title':'NASA Blue Marble Next Generation, December 2004, with topographic and bathymetric shading','source_url':NASA,'reference_url':'https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry/','credit':'NASA Earth Observatory / Reto Stöckli','source_dimensions':[21600,10800],'source_resolution':'2 km/pixel at equator','source_sha256':digest(image_path),'usage':'NASA media usage guidelines; educational and informational use','usage_url':'https://www.nasa.gov/nasa-brand-center/images-and-media/'},
        'roads':{'title':'Natural Earth 1:10m roads','version':'5.0.0','source_url':ROADS,'reference_url':'https://www.naturalearthdata.com/downloads/10m-cultural-vectors/roads/','license':'Public domain','source_sha256':digest(road_zip),'segments':len(features),'limitation':'Generalised regional road links, not a complete street network or a routing graph. Dataset version is not a claim of current road conditions.'},
        'places':{'title':'GeoNames cities15000, India subset','license':'CC BY 4.0','reference_url':'https://www.geonames.org/','source_sha256':digest(city_zip),'count':len(cities),'limitation':'Settlement coordinates and population are label-selection context, not scrap supply or measured waste generation.'},
        'limitation':'Historical satellite composite, not live imagery. Globe and camera tilt provide 3D viewing; no elevation terrain or building models. Higher zoom enlarges the same imagery. Roads do not determine simulated transport routes.',
        'tiles':files,
    }
    for name in ['roads.geojson','places.json']:
        manifest.setdefault('assets',[]).append({'path':name,'sha256':digest(OUT/name)})
    (OUT/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print(json.dumps({'tiles':len(files),'roads':len(features),'places':len(cities),'bytes':sum(f['bytes'] for f in files)}),flush=True)

if __name__ == '__main__':
    main()
