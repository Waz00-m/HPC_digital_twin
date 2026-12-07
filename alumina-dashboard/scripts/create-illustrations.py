import math, pathlib
out=pathlib.Path(__file__).resolve().parents[1] / 'dist' / 'assets'
SILVER='#bfd3e8';WHITE='#e3edfa';BLUE='#2269dc';DEEP='#13447d';DARK='#173450';ORANGE='#ff9c5b';GLOW='#80c2ff'
class Iso:
 def __init__(self,scale=28):self.faces=[];self.scale=scale;self.offset=(0,0,0);self.local=1;self.layer=0
 def p(self,x,y,z):return ((x-z)*.83*self.scale,(x+z)*.40*self.scale-y*.94*self.scale)
 def world(self,p):return tuple(p[i]*self.local+self.offset[i] for i in range(3))
 def face(self,points,color,shade=1):
  points=[self.world(p) for p in points];dep=self.layer+sum(x+z+y*.65 for x,y,z in points)/len(points)
  c=tuple(int(color[i:i+2],16) for i in (1,3,5));c='#'+''.join(f'{max(0,min(255,int(v*shade))):02x}' for v in c)
  self.faces.append((dep,'<polygon points="'+' '.join('%.2f,%.2f'%self.p(*p) for p in points)+'" fill="'+c+'" stroke="'+c+'" stroke-width=".45"/>'))
 def box(self,x,y,z,w,h,d,c=SILVER):
  x0,x1=x-w/2,x+w/2;y0,y1=y-h/2,y+h/2;z0,z1=z-d/2,z+d/2
  self.face([(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)],c,.78)
  self.face([(x1,y0,z0),(x1,y0,z1),(x1,y1,z1),(x1,y1,z0)],c,.6)
  self.face([(x0,y1,z0),(x0,y1,z1),(x1,y1,z1),(x1,y1,z0)],c,1.14)
 def cyl(self,x,y,z,r,h,c=SILVER,axis='z',inner=0):
  n=36
  def pt(a,v,rad=r):return (x+rad*math.cos(a),y+rad*math.sin(a),z+v) if axis=='z' else (x+rad*math.cos(a),y+v,z+rad*math.sin(a))
  for i in range(n):
   a,b=2*math.pi*i/n,2*math.pi*(i+1)/n
   self.face([pt(a,-h/2),pt(b,-h/2),pt(b,h/2),pt(a,h/2)],c,.62+.35*(math.sin(a)+1)/2)
   if inner:
    self.face([pt(a,h/2),pt(b,h/2),pt(b,h/2,inner),pt(a,h/2,inner)],c,.8+.3*math.sin(a)**2)
    self.face([pt(a,-h/2,inner),pt(b,-h/2,inner),pt(b,h/2,inner),pt(a,h/2,inner)],DARK,.8)
   else:self.face([pt(a,h/2),pt(b,h/2),(x,y,z+h/2) if axis=='z' else (x,y+h/2,z)],c,1.12)
 def svg(self,view):
  return '<svg xmlns="http://www.w3.org/2000/svg" viewBox="'+view+'"><defs><filter id="shadow"><feGaussianBlur stdDeviation="10"/></filter><radialGradient id="pool"><stop stop-color="#ffbd79"/><stop offset="1" stop-color="#ff6829"/></radialGradient></defs><ellipse cx="0" cy="115" rx="220" ry="52" fill="#00102d" opacity=".6" filter="url(#shadow)"/>'+''.join(v for d,v in sorted(self.faces,key=lambda a:a[0]))+'</svg>'
def base(s,w=7,d=4.5):
 old=s.layer;s.layer=-1000;s.box(0,-.25,0,w,.4,d,DARK);s.box(0,-.02,0,w-.12,.06,d-.12,SILVER);s.layer=old
def panel(s,x,z):s.box(x,.8,z,.65,1.6,.5,DARK);s.box(x,1.1,z+.26,.48,.46,.02,GLOW);s.box(x,.65,z+.26,.45,.1,.02,BLUE)
def conveyor(s,x,z,length=3,y=.65):
 s.box(x,y-.15,z,length,.18,1.7,DEEP)
 for i in range(int(length/.34)):s.cyl(x-length/2+.18+i*.34,y,z,.12,1.65,SILVER)
def coil(s,x,y,z,r=1.25,w=1.7):
 s.cyl(x,y,z,r,w,SILVER,inner=r*.48)
 for i in range(5):s.cyl(x,y,z+w/2+.01+i*.008,r-i*.06,.018,WHITE if i%2 else SILVER,inner=r-i*.06-.035)
def mill(s,hot=False):
 base(s,8,4.5);conveyor(s,-2.7,0,2.2,.9);conveyor(s,2.7,0,2.2,.9)
 for z in [-1.1,1.1]:s.box(0,1.6,z,1.3,2.8,.36,BLUE);s.box(0,3.05,z,1.65,.22,.6,SILVER);s.cyl(0,3.48,z,.2,.5,DEEP,'y')
 for y,r in [(.65,.35),(1.3,.25),(1.9,.25),(2.55,.35)]:s.cyl(0,y,0,r,2.5,WHITE)
 s.box(-2,1.6,0,3,.1,1.6,ORANGE if hot else SILVER);s.box(2,1.6,0,3,.04,1.6,SILVER);panel(s,3.1,1.7)
def model(s,i):
 if i==0:
  base(s,6.5,4.8);s.box(-.3,.8,0,3.3,1.7,2.8,DEEP);s.box(-.3,1.68,0,3.45,.18,3,SILVER);s.box(-.3,1.8,0,2.9,.08,2.4,ORANGE)
  for z in [-1.3,1.3]:s.box(-.3,1.92,z,3.4,.25,.2,WHITE)
  for x in [-1.95,1.35]:s.box(x,1.92,0,.2,.25,2.8,WHITE)
  s.cyl(-1.7,2.6,-1.8,.22,3,DEEP,'y');s.cyl(-1.7,4.12,-1.8,.27,.13,SILVER,'y');s.box(1.8,1.2,0,1.3,.1,.5,ORANGE)
  for j in range(3):s.box(2.4,.15+j*.2,-.8,.8,.18,1.4,WHITE)
  for j in range(7):s.box(-1.5+(j%3)*.5,.3+(j//3)*.2,1.8,.45,.14,.3,SILVER)
  panel(s,2.5,1.6)
 elif i==1:
  base(s);conveyor(s,0,0,6.3);s.box(0,.9,0,4,.3,1.5,SILVER)
  for x in [-1.8,1.8]:s.box(x,1.7,-1.05,.4,3.1,.5,BLUE)
  s.box(0,3.1,-1.05,4.2,.5,.6,BLUE);s.box(0,2.55,-.3,.7,.8,1.2,DEEP);s.cyl(0,2.1,0,.5,.2,SILVER,'y');s.cyl(1.8,1.3,0,.55,.09,WHITE);panel(s,2.9,1.5)
 elif i in [2,5,7]:mill(s,i==2)
 elif i==3:
  base(s);conveyor(s,-2,0,2.7,1.3);s.box(-1,1.6,0,3.8,.05,1.6,SILVER)
  for z in [-1.35,1.35]:s.box(1.1,.7,z,1.7,1.4,.4,BLUE)
  coil(s,1.1,1.6,0);panel(s,-2.7,1.5)
 elif i==4:
  base(s);s.box(0,1.3,0,6.4,.05,1.6,SILVER)
  for x in [-2,-1,0,1,2]:
   s.cyl(x,1.07,0,.2,2.2,WHITE)
   for z in [-1.2,1.2]:s.box(x,.5,z,.23,1.1,.3,BLUE)
  for z in [-1.4,1.4]:s.box(0,1.4,z,6.5,.12,.1,DEEP)
  panel(s,2.6,1.8)
 elif i==6:
  base(s);conveyor(s,0,0,6,.7);s.box(0,1.05,0,6.4,.045,1.6,SILVER)
  for x in [-1.8,1.8]:
   for z in [-1.2,1.2]:s.box(x,1.25,z,.2,2.5,.2,BLUE)
   s.box(x,2.45,0,.3,.25,2.5,DEEP);s.box(x,2.2,0,.5,.2,.5,GLOW)
  panel(s,2.8,1.6);panel(s,-2.8,1.6)
 else:
  base(s,7,5);coil(s,-.7,1.6,0,1.4,2)
  for z in [-1.35,1.35]:s.box(-.7,.15,z,3,.25,.25,DEEP)
  s.box(2.2,.6,0,1.7,1.2,2.5,DEEP)
  for j in range(6):s.box(2.2,1.3+j*.09,0,1.8,.045,2.5,SILVER)
  panel(s,-2.8,1.7)
for i in range(9):
 s=Iso(36);model(s,i);(out/f'stage-{i}.svg').write_text(s.svg('-280 -220 560 420'))
s=Iso(22);s.layer=-2000;s.box(0,-.65,0,21,.65,17,DEEP);s.box(0,-.28,0,20.8,.08,16.8,'#2d5380');s.layer=0
positions=[(-6,0,-5.5),(0,0,-5.5),(6,0,-5.5),(6,0,0),(0,0,0),(-6,0,0),(-6,0,5.5),(0,0,5.5),(6,0,5.5)]
for i,(x,y,z) in enumerate(positions):
 s.offset=(x,0,z);s.local=.66;model(s,i)
s.offset=(0,0,0);s.local=1
for p,q in zip(positions,positions[1:]):s.box((p[0]+q[0])/2,-.19,(p[2]+q[2])/2,abs(p[0]-q[0]) or .08,.04,abs(p[2]-q[2]) or .08,GLOW)
(out/'plant.svg').write_text(s.svg('-410 -300 820 600'))
print('Created 10 isometric illustrations')
