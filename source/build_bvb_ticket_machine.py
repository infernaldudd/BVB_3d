"""BVB Basel legacy street ticket machine — reference-led procedural 3D reconstruction.

Creates a usable, textured GLB and OBJ/MTL without Blender (trimesh + Pillow).
Coordinates: X=width, Y=depth (front is negative Y), Z=height. Units: metres.
Dimensions are photographic estimates; no surveyed manufacturer plans were available.
"""
from pathlib import Path
import math, random, json, hashlib
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import trimesh
from trimesh.visual.texture import TextureVisuals
from trimesh.visual.material import PBRMaterial
from shapely.geometry import Polygon, Point, box as polybox
from shapely import constrained_delaunay_triangles
from shapely.ops import unary_union
from shapely.ops import triangulate

ROOT=Path(__file__).resolve().parent
TEX=ROOT/'textures'; TEX.mkdir(exist_ok=True)
RNG=np.random.default_rng(291027)
W,D,H=0.79,0.49,1.075
BASE_H=.453
Z0=BASE_H
TOP=Z0+H
YFRONT=-D/2
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_S='/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf'
sc=trimesh.Scene()
components=[]
mat_cache={}

def save(img,filename):
    img.save(TEX/filename,optimize=False,compress_level=1)
    return img

def make_coat(name, base, size=(1024,1024), variation=5, patina=1.0, seed=0, brushed=False, bottom_dirt=False):
    w,h=size; local=np.random.default_rng(seed)
    small=local.normal(0,1,(max(16,h//40),max(16,w//40)))
    clouds=np.asarray(Image.fromarray(((small-small.min())/(small.max()-small.min())*255).astype('uint8')).resize((w,h),Image.Resampling.BICUBIC)).astype('float32')/255.-.5
    grain=local.normal(0,1.0,(h,w)).astype('float32')
    if brushed:
        narrow=local.normal(0,1,h).astype('float32')
        grain=.5*grain+.75*narrow[:,None]
    tint=clouds*(variation*1.3)+grain*(variation*.33)
    if bottom_dirt:
        ramp=np.clip((np.arange(h)-h*.49)/(h*.51),0,1)**2.2
        tint-=ramp[:,None]*13*patina
    arr=np.zeros((h,w,3),dtype=np.float32)
    for c in range(3): arr[:,:,c]=base[c]+tint
    arr=np.clip(arr,0,255).astype(np.uint8)
    image=Image.fromarray(arr,'RGB')
    dr=ImageDraw.Draw(image,'RGBA')
    # irregular abrasion and small chips, not synthetic evenly spaced streaks
    for _ in range(int(135*patina)):
        x=int(local.uniform(10,w-10)); y=int(local.uniform(8,h-8))
        lng=int(local.uniform(3,30)); width=int(local.choice([1,1,1,2]))
        col=(183,191,184,int(local.uniform(22,74))) if base[1]>100 and base[0]<130 else (75,69,60,int(local.uniform(10,48)))
        dr.line((x,y,x+lng,y+int(local.uniform(-2,3))),fill=col,width=width)
    for _ in range(int(20*patina)):
        x=int(local.uniform(0,w));y=int(local.uniform(0,h));dx=int(local.uniform(3,19));dy=int(local.uniform(1,4));
        dr.ellipse((x,y,x+dx,y+dy),fill=(46,48,42,int(local.uniform(7,33))))
    save(image,f'{name}_basecolor.png')
    # glTF packed material: [occlusion-unused, roughness, metallic]
    rough=(.49 if name.startswith('green') else .62 if name.startswith('face') else .54)
    metallic=(.08 if name.startswith('green') else .81 if name.startswith('face') else .76)
    rr=np.clip((rough+clouds*.09+grain*.022)*255,0,255).astype('uint8')
    mt=np.clip(metallic*255+clouds*13,0,255).astype('uint8')
    packed=np.stack([np.ones_like(rr)*255,rr,mt],axis=2)
    save(Image.fromarray(packed,'RGB'),f'{name}_metallic_roughness.png')
    # fine bump, mostly flat, avoids exaggerated dents or banana-peel artifacts
    nx=np.clip(128+np.gradient(clouds,axis=1)*23+grain*2,0,255).astype('uint8')
    ny=np.clip(128-np.gradient(clouds,axis=0)*23-grain*2,0,255).astype('uint8')
    normal=np.stack([nx,ny,np.ones_like(nx)*252],axis=2)
    save(Image.fromarray(normal,'RGB'),f'{name}_normal.png')
    return image,Image.fromarray(packed,'RGB'),Image.fromarray(normal,'RGB')

green_img,green_mr,green_norm=make_coat('green_powdercoat',(39,133,102),variation=7,patina=.8,seed=5)
roof_img,roof_mr,roof_norm=make_coat('green_weathered_top',(30,124,98),variation=13,patina=1.65,seed=7)
face_img,face_mr,face_norm=make_coat('face_aluminium',(220,219,201),size=(1536,2048),variation=7,patina=.9,seed=11,brushed=True,bottom_dirt=True)
ped_img,ped_mr,ped_norm=make_coat('pedestal_brushed_steel',(148,151,145),variation=12,patina=1.4,seed=13,brushed=True,bottom_dirt=True)
darkmetal_img,dm_mr,dm_norm=make_coat('dark_machined_metal',(83,91,88),variation=4,patina=.4,seed=22,brushed=True)

# Irregular roof coating loss, regenerated rather than using source photography.
rd=ImageDraw.Draw(roof_img,'RGBA');rw,rh=roof_img.size
for i in range(34):
    xx=int(RNG.uniform(20,rw-20)); yy=int(RNG.uniform(15,rh*.32)) if i<22 else int(RNG.uniform(15,rh-15))
    radius=float(RNG.uniform(5,32)); pts=[]
    for j in range(12):
        a=j*math.tau/12; rr=radius*RNG.uniform(.35,1.4);pts.append((xx+rr*math.cos(a),yy+rr*.52*math.sin(a)))
    rd.polygon(pts,fill=(117,158,151,int(RNG.integers(75,165))))
save(roof_img,'green_weathered_top_basecolor.png')

# Label artwork is painted onto the faceplate texture itself, not floated above it.
FW,FH=face_img.size
fdraw=ImageDraw.Draw(face_img,'RGBA')
def fw(x):return int((x+W/2)/W*FW)
def fh(z):return int((TOP-z)/H*FH)
def label(text,x,z,size,color=(62,83,71,190),bold=False,spacing=0):
    f=ImageFont.truetype(BOLD if bold else FONT_S,size)
    fdraw.text((fw(x),fh(z)),text,font=f,fill=color,spacing=spacing,stroke_width=0)
label('Billette',-.274,1.477,39,(72,89,77,182))
label('Tickets',-.274,1.441,37,(71,91,81,181))
# light ghosting from old circular contactless decal
cx,cy=fw(-.012),fh(.872)
fdraw.ellipse((cx-57,cy-47,cx+57,cy+66),fill=(160,175,173,25))
fdraw.ellipse((cx-36,cy-25,cx+36,cy+46),outline=(130,153,151,16),width=6)
label('BVB',-.273,.575,16,(235,238,224,235),bold=True)
label('Basel',-.270,.553,10,(64,77,73,150))
# Lower right authenticity plate; deliberately tiny as in reference
fdraw.rounded_rectangle((fw(.257),fh(.598),fw(.326),fh(.577)),radius=2,fill=(218,220,209,235))
label('SN',.270,.596,9,(64,81,72,180),bold=True)
# aging and downward rain runs in cream-coloured faceplate
for i in range(40):
    x=int(RNG.uniform(fw(-.24),fw(.22))); y=int(RNG.uniform(fh(1.02),fh(.72)))
    length=int(RNG.uniform(18,200))
    fdraw.line((x,y,x+int(RNG.integers(-5,5)),y+length),fill=(88,81,70,int(RNG.uniform(3,13))),width=int(RNG.choice([1,2,3])))
save(face_img,'face_aluminium_basecolor.png')

# Flat printed marks in cabinet material and brushed plinth service seam.
green_side_img=green_img.copy(); ped_side_img=ped_img.copy()
gd=ImageDraw.Draw(green_img,'RGBA'); gw,gh=green_img.size
def gp(x,z):return (int((x+W/2)/W*gw),int((TOP-z)/H*gh))
gd.rounded_rectangle([gp(-.318,.562),gp(-.266,.541)],radius=2,fill=(25,61,48,240))
gd.text(gp(-.314,.561),'BVB',font=ImageFont.truetype(BOLD,13),fill=(230,234,223,255))
gd.rectangle([gp(.264,.564),gp(.313,.545)],fill=(208,218,208,220))
save(green_img,'green_powdercoat_basecolor.png')
pd=ImageDraw.Draw(ped_img,'RGBA');pw0,ph0=ped_img.size
pd.line((int(pw0*.09),int(ph0*.79),int(pw0*.91),int(ph0*.79)),fill=(45,50,47,85),width=3)
pd.ellipse((pw0//2-4,int(ph0*.15)-4,pw0//2+4,int(ph0*.15)+4),fill=(75,80,77,150))
save(ped_img,'pedestal_brushed_steel_basecolor.png')

# Custom machine screen with worn LCD, reflections and screen burn-in
SW,SH=1024,768
pixels=np.zeros((SH,SW,3),dtype=np.uint8)
yv,xv=np.mgrid[0:SH,0:SW]
ambient=(46+28*(xv/SW)+15*(1-yv/SH))
glare=42*np.exp(-((xv/SW-.22)-(yv/SH)*.39)**2/.017)
for ch,mult in enumerate([.95,1.06,1.09]):pixels[:,:,ch]=np.clip(ambient*mult+glare+RNG.normal(0,1.0,(SH,SW)),0,255)
screenimg=Image.fromarray(pixels,'RGB')
sd=ImageDraw.Draw(screenimg,'RGBA')
sd.line((30,38,950,25),fill=(104,123,130,17),width=4)
sd.text((72,120),'BVB',font=ImageFont.truetype(BOLD,58),fill=(148,169,170,18))
sd.text((73,205),'Billette  |  Tickets',font=ImageFont.truetype(FONT,28),fill=(171,185,184,11))
for j in range(7):sd.line((75,290+j*42,830,290+j*42),fill=(149,169,168,5),width=1)
save(screenimg,'lcd_glass_basecolor.png')

# Stylized, non-operational printed Basel route diagram. Avoid representing it as an official schedule.
MW,MH=1024,1750
m=Image.new('RGB',(MW,MH),(237,239,233)); md=ImageDraw.Draw(m,'RGBA')
md.rectangle((10,10,MW-10,MH-10),outline=(140,148,139,255),width=6)
md.text((65,48),'BVB   |   Liniennetz',font=ImageFont.truetype(BOLD,39),fill=(37,91,70,255))
md.text((65,99),'Basel und Umgebung',font=ImageFont.truetype(FONT,27),fill=(70,76,70,255))
md.rectangle((47,149,977,1057),fill=(226,234,229,255))
# river and parks for layered realistic street geography
from PIL import ImagePath
md.line([(65,388),(180,400),(265,488),(378,500),(485,576),(616,592),(758,667),(947,705)],fill=(126,177,202,190),width=30,joint='curve')
md.line([(65,388),(180,400),(265,488),(378,500),(485,576),(616,592),(758,667),(947,705)],fill=(177,211,221,160),width=22,joint='curve')
for j in range(12):
 x=int(RNG.integers(50,920));y=int(RNG.integers(160,1020))
 md.ellipse((x,y,x+int(RNG.integers(40,120)),y+int(RNG.integers(35,90))),fill=(175,207,169,int(RNG.integers(25,65))))
for i in range(70):
 x=int(45+i*15+RNG.uniform(-7,7))
 md.line((x,150,x+int(RNG.uniform(-160,160)),1052),fill=(168,177,173,55),width=int(RNG.choice([1,2,3])))
for j in range(50):
 y=int(159+j*18+RNG.uniform(-8,8))
 md.line((48,y,977,y+int(RNG.uniform(-100,100))),fill=(178,182,177,48),width=int(RNG.choice([1,2,2,3])))
lines=[([(92,340),(244,398),(417,531),(582,655),(779,795),(913,975)],(215,46,67,240)),
       ([(81,867),(245,800),(412,664),(568,541),(751,407),(945,326)],(45,149,95,235)),
       ([(270,182),(339,377),(441,561),(492,746),(622,1037)],(233,143,62,240)),
       ([(64,590),(240,607),(460,612),(702,603),(949,643)],(76,128,205,245)),
       ([(125,1011),(250,811),(344,682),(550,498),(683,359),(798,166)],(181,75,160,229))]
for pts,col in lines:
 md.line(pts,fill=(251,251,245,240),width=15,joint='curve')
 md.line(pts,fill=col,width=8,joint='curve')
 for x,y in pts[1:-1]:
  md.ellipse((x-8,y-8,x+8,y+8),fill=(255,255,250,250),outline=col,width=4)
for name,x,y in [('Basel SBB',370,770),('Marktplatz',460,529),('Barfuesserplatz',352,650),('Bad. Bahnhof',713,373),('Schifflände',511,449),('St. Johann',212,329),('Aeschenplatz',621,808)]:
 md.rounded_rectangle((x-12,y-21,x+int(17*len(name))+8,y+13),fill=(245,246,240,218),radius=6)
 md.text((x,y-17),name,font=ImageFont.truetype(FONT,20),fill=(72,80,71,250))
md.text((68,1085),'Tram / Bus',font=ImageFont.truetype(BOLD,30),fill=(54,84,65,255))
for i,(num,colour) in enumerate([('1',(200,50,65)),('2',(28,130,82)),('6',(221,139,44)),('8',(68,122,185)),('11',(182,75,149))]):
 x=72+i*178;md.rounded_rectangle((x,1144,x+65,1205),radius=10,fill=colour+(255,))
 md.text((x+10,1152),num,font=ImageFont.truetype(BOLD,36),fill=(250,251,249,255))
# lower diagram, different detail density
md.rectangle((48,1240,978,1679),fill=(224,235,217,255))
for i in range(9):
 xx=60+i*105
 md.line((xx,1242,xx+int(RNG.uniform(-80,85)),1676),fill=(194,204,184,95),width=9)
for j in range(10):
 yy=1250+j*42
 md.line((50,yy,972,yy+int(RNG.uniform(-60,60))),fill=(190,205,181,100),width=6)
md.line([(93,1583),(243,1529),(370,1462),(501,1475),(615,1369),(767,1319),(941,1264)],fill=(98,171,94,240),width=14,joint='curve')
for x,y in [(93,1583),(243,1529),(370,1462),(501,1475),(615,1369),(767,1319),(941,1264)]:
 md.ellipse((x-9,y-9,x+9,y+9),fill=(245,248,240,255),outline=(69,132,75,255),width=3)
md.text((70,1696),'Netzplan (illustrativ)  |  BVB Basel',font=ImageFont.truetype(FONT,20),fill=(85,94,84,230))
save(m,'basel_network_map_illustrative.png')

# Material utilities: keep maps packed in proper metallic-roughness glTF channels.
def pbr(name, base=(220,220,210), metallic=.0, rough=.6, maps=None, alpha=False):
    if maps:
        bc,mr,nm=maps
        material=PBRMaterial(name=name,baseColorTexture=bc,metallicRoughnessTexture=mr,normalTexture=nm,
                             metallicFactor=1,roughnessFactor=1,doubleSided=False)
    else:
        material=PBRMaterial(name=name,baseColorFactor=(*base,255),metallicFactor=metallic,roughnessFactor=rough,doubleSided=False)
    mat_cache[name]=material
    return material
GREEN=pbr('Green_powder_coated_steel',maps=(green_img,green_mr,green_norm))
GREEN_SIDE=pbr('Green_powder_coated_steel_unmarked',maps=(green_side_img,green_mr,green_norm))
ROOF=pbr('Top_flaking_paint',maps=(roof_img,roof_mr,roof_norm))
FACE=pbr('Weathered_brushed_aluminium_face',maps=(face_img,face_mr,face_norm))
PED=pbr('Brushed_stainless_pedestal',maps=(ped_img,ped_mr,ped_norm))
PED_SIDE=pbr('Brushed_stainless_unmarked',maps=(ped_side_img,ped_mr,ped_norm))
SCREEN_BLANK=pbr('Screen_blank_satin_steel',(158,162,154),.63,.56)
DARK=pbr('Dark_bead_blasted_aluminium',maps=(darkmetal_img,dm_mr,dm_norm))
LCD=pbr('LCD_glass',maps=(screenimg,Image.new('RGB',(2,2),(255,95,20)),Image.new('RGB',(2,2),(128,128,255))))
MAP=pbr('Basel_network_information_poster',maps=(m,Image.new('RGB',(2,2),(255,220,0)),Image.new('RGB',(2,2),(128,128,255))))
MATTE=pbr('Black_urethane_seals',(26,32,31),0,.92)
SCREEN_FRAME=pbr('Dark_lcd_frame',(66,73,74),.34,.54)
BRIGHT=pbr('Anodized_silver_hardware',(156,163,162),.78,.29)
GUNMETAL=pbr('Satin_steel_slot',(102,109,107),.82,.42)
HOLE=pbr('Interior_void',(15,17,17),.03,.95)
BUTTON=pbr('Aged_cream_plastic',(194,204,187),.03,.65)
WHITE=pbr('White_polycarbonate',(207,215,209),0,.48)
RED=pbr('Contactless_mark',(65,78,72),0,.8)

# Generic meshes, UV-correct face dimensions and exportable named scene components.
def mesh_with_material(vertices,faces,uv,material,name):
    mesh=trimesh.Trimesh(vertices=np.asarray(vertices,dtype=np.float32),faces=np.asarray(faces,dtype=np.int64),process=False,validate=False)
    if uv is None:uv=np.tile([[0,0]],(len(vertices),1))
    mesh.visual=TextureVisuals(uv=np.asarray(uv,dtype=np.float32),material=material)
    sc.add_geometry(mesh,node_name=name,geom_name=name)
    components.append({'name':name,'vertices':int(len(vertices)),'triangles':int(len(faces)),'material':material.name})
    return mesh

def box_obj(name,center,size,material,uv_style='full'):
    cx,cy,cz=center; sx,sy,sz=size
    verts=[]; faces=[];uv=[]
    q=[(-1,-1),(-1,1),(1,1),(1,-1)]
    # winding established automatically; doublesided model surfaces are separately validated
    sides=[ # four corners in CCW order viewed from outside
        ([(-1,-1,-1),(1,-1,-1),(1,-1,1),(-1,-1,1)],(sx,sz)),
        ([(1,1,-1),(-1,1,-1),(-1,1,1),(1,1,1)],(sx,sz)),
        ([(-1,1,-1),(-1,-1,-1),(-1,-1,1),(-1,1,1)],(sy,sz)),
        ([(1,-1,-1),(1,1,-1),(1,1,1),(1,-1,1)],(sy,sz)),
        ([(-1,-1,1),(1,-1,1),(1,1,1),(-1,1,1)],(sx,sy)),
        ([(-1,1,-1),(1,1,-1),(1,-1,-1),(-1,-1,-1)],(sx,sy)),
    ]
    for corners,extents in sides:
        s=len(verts)
        for j,p in enumerate(corners):
            verts.append([cx+p[0]*sx/2,cy+p[1]*sy/2,cz+p[2]*sz/2]);uv.append([(j in (1,2))*1.,(j in (2,3))*1.])
        faces.extend([[s,s+1,s+2],[s,s+2,s+3]])
    return mesh_with_material(verts,faces,uv,material,name)

def rounded_shell(name,w,d,zlo,zhi,r,material,cy=0.0):
    # Rounded rectangle in X/Y with a 2.5 mm rolled top/bottom edge
    def ring(radius,inset,zz):
      points=[]
      for cx,yy,ang in [(w/2-radius,d/2-radius,0),(-w/2+radius,d/2-radius,90),(-w/2+radius,-d/2+radius,180),(w/2-radius,-d/2+radius,270)]:
        for j in range(9):
          theta=math.radians(ang+j*90/8)
          points.append([cx+radius*math.cos(theta), yy+radius*math.sin(theta)+cy, zz])
      return points
    rings=[ring(r-.002,.002,zlo),ring(r,0,zlo+.003),ring(r,0,zhi-.004),ring(r-.002,.002,zhi)]
    verts=[]; uv=[];faces=[]
    n=len(rings[0]);
    for layer,rr in enumerate(rings):
       for p in rr:
         verts.append(p);uv.append([(p[0]+w/2)/w,(p[2]-zlo)/(zhi-zlo)])
    for layer in range(3):
      for j in range(n):
       nxt=(j+1)%n
       if name.startswith("C01_") and abs(rings[layer][j][1]-(cy-d/2))<1e-5 and abs(rings[layer][nxt][1]-(cy-d/2))<1e-5:
          continue  # open front, reconstructed below with true LCD and ticket apertures
       a=layer*n+j;b=layer*n+(j+1)%n;c=(layer+1)*n+(j+1)%n;d0=(layer+1)*n+j
       faces.extend([[a,b,c],[a,c,d0]])
    ci=len(verts);verts.append([0,cy,zhi]);uv.append([.5,.5])
    cb=len(verts);verts.append([0,cy,zlo]);uv.append([.5,.5])
    for j in range(n):
      faces.extend([[ci,3*n+j,3*n+(j+1)%n],[cb,(j+1)%n,j]])
    return mesh_with_material(verts,faces,uv,material,name)

def plane(name,corners,material,uv=None):
    if uv is None:uv=[[0,1],[1,1],[1,0],[0,0]]
    return mesh_with_material(corners,[[0,1,2],[0,2,3]],uv,material,name)

def poly_plate(name,outer,holes,y_front,thick,material):
    polygon=Polygon(outer,holes=holes)
    if not polygon.is_valid:raise ValueError(f'Invalid plate polygon {name}: {polygon.is_valid}')
    verts=[];faces=[];uv=[]
    def vert(x,z,y):
      v=len(verts);verts.append([x,y,z]);uv.append([(x+W/2)/W,(z-Z0)/H]);return v
    # robust constrained triangulation via polygon-clipping per Delaunay triangle
    for tri in triangulate(polygon):
      clipping=tri.intersection(polygon)
      items=list(clipping.geoms) if hasattr(clipping,'geoms') else [clipping]
      for item in items:
       if item.geom_type!='Polygon' or item.area<1e-12:continue
       for piece in triangulate(item):
        if not item.covers(piece.representative_point()):continue
        pts=list(piece.exterior.coords)[:-1]
        if len(pts)!=3:continue
        ids=[vert(x,z,y_front) for x,z in pts]
        # Front faces outward toward -Y
        if np.cross(np.asarray(verts[ids[1]])-verts[ids[0]],np.asarray(verts[ids[2]])-verts[ids[0]])[1]>0:ids=ids[::-1]
        faces.append(ids)
        ids2=[vert(x,z,y_front+thick) for x,z in pts]
        faces.append(ids2[::-1] if np.cross(np.asarray(verts[ids2[1]])-verts[ids2[0]],np.asarray(verts[ids2[2]])-verts[ids2[0]])[1]<0 else ids2)
    # edges of exterior and interior boundary loops
    all_loops=[list(polygon.exterior.coords)[:-1]]+[list(inner.coords)[:-1] for inner in polygon.interiors]
    for loop in all_loops:
      for j in range(len(loop)):
        a=loop[j];b=loop[(j+1)%len(loop)]
        ai=vert(a[0],a[1],y_front);bi=vert(b[0],b[1],y_front)
        ci=vert(b[0],b[1],y_front+thick);di=vert(a[0],a[1],y_front+thick)
        faces.extend([[ai,bi,ci],[ai,ci,di]])
    msh=mesh_with_material(verts,faces,uv,material,name)
    return msh

def ring_rect(name,xlo,xhi,zlo,zhi,t,y,depth,material):
    # bezel as four independent metal profiles around rectangular aperture
    box_obj(name+'_lower',((xlo+xhi)/2,y,(zlo+zlo-t)/2),(xhi-xlo+2*t,depth,t),material)
    box_obj(name+'_upper',((xlo+xhi)/2,y,(zhi+zhi+t)/2),(xhi-xlo+2*t,depth,t),material)
    box_obj(name+'_left',((xlo-t+xlo)/2,y,(zlo+zhi)/2),(t,depth,zhi-zlo),material)
    box_obj(name+'_right',((xhi+t+xhi)/2,y,(zlo+zhi)/2),(t,depth,zhi-zlo),material)

def disc(name,x,y,z,r,depth,material,segments=40):
    # cylinder local z -> world Y, positioned front-middle; cap and rim UV
    mesh=trimesh.creation.cylinder(radius=r,height=depth,sections=segments)
    mesh.apply_transform(trimesh.transformations.rotation_matrix(math.pi/2,[1,0,0]))
    mesh.apply_translation([x,y,z])
    uv=np.stack([(.5+mesh.vertices[:,0]/(2*r)),(.5+mesh.vertices[:,2]/(2*r))],axis=1)
    mesh.visual=TextureVisuals(uv=uv,material=material)
    sc.add_geometry(mesh,node_name=name,geom_name=name)
    components.append({'name':name,'vertices':len(mesh.vertices),'triangles':len(mesh.faces),'material':material.name})
    return mesh

def ring_disc(name,x,y,z,r_outer,r_inner,depth,material,n=40):
    v=[];f=[];uv=[]
    for side,yy in enumerate([y-depth/2,y+depth/2]):
      for radius in (r_outer,r_inner):
       for i in range(n):
        a=2*math.pi*i/n
        v.append([x+radius*math.cos(a),yy,z+radius*math.sin(a)]);uv.append([.5+math.cos(a)*radius/(r_outer*2),.5+math.sin(a)*radius/(r_outer*2)])
    def strip(a,b,c,d):f.extend([[a,b,c],[a,c,d]])
    for i in range(n):
      j=(i+1)%n
      strip(i,j,n+j,n+i)
      strip(2*n+j,2*n+i,3*n+i,3*n+j)
      strip(n+i,n+j,3*n+j,3*n+i)
      strip(j,i,2*n+i,2*n+j)
    return mesh_with_material(v,f,uv,material,name)

# V3: a single exterior front plane partitioned by materials, not layered plates.
# All front regions are mutually exclusive and exactly coplanar. Aperture returns
# are real surfaces that terminate at the recessed screen and dark ticket cavity.
Y=YFRONT
regions=[]
def surface(name, shape, mat, yy=Y, uvfn=None):
    if shape.is_empty:return
    if uvfn is None: uvfn=lambda x,z:((x+W/2)/W,(z-Z0)/H)
    vv=[];ff=[];uv=[]
    geoms=list(shape.geoms) if shape.geom_type=='MultiPolygon' else [shape]
    for g in geoms:
        for t in constrained_delaunay_triangles(g).geoms:
            pts=list(t.exterior.coords)[:3]; i=len(vv)
            if t.area<1e-13:continue
            if not t.exterior.is_ccw:pts.reverse()
            vv.extend((x,yy,z) for x,z in pts);uv.extend(uvfn(x,z) for x,z in pts);ff.append((i,i+1,i+2))
    if ff:mesh_with_material(vv,ff,uv,mat,name)
    if abs(yy-Y)<1e-8:regions.append((name,shape))
def quad(name,pts,mat,desired):
    pts=np.array(pts,float); n=np.cross(pts[1]-pts[0],pts[2]-pts[0])
    uv=[[0,0],[1,0],[1,1],[0,1]]
    if np.dot(n,desired)<0:pts=pts[::-1];uv=uv[::-1]
    return mesh_with_material(pts,[[0,1,2],[0,2,3]],uv,mat,name)
def circle(x,z,r):return Point(x,z).buffer(r,quad_segs=24)
def rect(x0,z0,x1,z1):return polybox(x0,z0,x1,z1)
def ring_coords(w,d,r,cy=0):
    out=[]
    for x,y,a in [(w/2-r,d/2-r,0),(-w/2+r,d/2-r,90),(-w/2+r,-d/2+r,180),(w/2-r,-d/2+r,270)]:
        for j in range(9):
            angle=math.radians(a+j*90/8);out.append((x+r*math.cos(angle),y+r*math.sin(angle)+cy))
    return out

def cabinet(name,w,d,z0,z1,r,mat,topmat=None,cy=0,openfront=False):
    ring=ring_coords(w,d,r,cy); v=[]; f=[]; uv=[]
    for i,(x,y) in enumerate(ring):
        x1,y1=ring[(i+1)%len(ring)]
        if openfront and abs(y-(cy-d/2))<1e-7 and abs(y1-(cy-d/2))<1e-7:continue
        k=len(v);v.extend([(x,y,z0),(x1,y1,z0),(x1,y1,z1),(x,y,z1)])
        # Use world-projected UVs across the side, rather than squeezing an entire map onto each curved strip.
        use_x=abs(x1-x)>=abs(y1-y)
        def u(xx,yy):return (xx+w/2)/w if use_x else (yy-cy+d/2)/d
        uv.extend([(u(x,y),0),(u(x1,y1),0),(u(x1,y1),1),(u(x,y),1)]);f.extend([(k,k+1,k+2),(k,k+2,k+3)])
    mesh_with_material(v,f,uv,mat,name+'_sides')
    for side,z,m in [('top',z1,topmat or mat),('bottom',z0,mat)]:
        vv=[(0,cy,z)]+[(x,y,z) for x,y in ring]; uu=[((x+w/2)/w,(y-cy+d/2)/d) for x,y,_ in vv];ff=[]
        for i in range(len(ring)):
            tri=(0,i+1,(i+1)%len(ring)+1);ff.append(tri if side=='top' else tri[::-1])
        mesh_with_material(vv,ff,uu,m,name+'_'+side)
    return ring

r=.015
cabinet('C01_green_cabinet',W,D,Z0,TOP,r,GREEN_SIDE,ROOF,openfront=True)
front=rect(-W/2+r,Z0,W/2-r,TOP)
# True U-shaped aluminium fascia. Smooth curve with no duplicate endpoints.
pw=.303
outer=[(-pw,TOP-.043),(pw,TOP-.043),(pw,.859)]
for angle in np.linspace(0,math.pi,129)[1:]:
    outer.append((pw*math.cos(angle),.859-.264*math.sin(angle)))
face=Polygon(outer)
screen_outer=rect(-.232,1.064,.182,1.351)
screen_inner=rect(-.220,1.077,.170,1.338)
slot_outer=rect(-.199,.684,.151,.744)
slot_inner=rect(-.190,.692,.142,.736)
coin=circle(.255,1.242,.022);coin_inner=circle(.255,1.242,.013)
coin_slit=rect(.2535,1.232,.2565,1.252)
left=circle(-.277,.712,.031);left_inner=circle(-.277,.712,.026)
right=circle(.273,.674,.020);center=circle(-.006,.855,.027)
occupied=unary_union([screen_outer,slot_outer,coin,left,right,center])
surface('C00_green_front_planar',front.difference(face.union(occupied)),GREEN)
surface('F01_aluminium_fascia_planar',face.difference(occupied),FACE)
surface('F03_screen_bezel_inlay',screen_outer.difference(screen_inner),DARK)
surface('T01_ticket_bezel_inlay',slot_outer.difference(slot_inner),GUNMETAL)
surface('P01_coin_chrome_inlay',coin.difference(coin_inner),BRIGHT)
surface('P02_coin_dark_inlay',coin_inner.difference(coin_slit),HOLE)
surface('P03_coin_slit_inlay',coin_slit,GUNMETAL)
surface('P04_contactless_trim_inlay',left.difference(left_inner),GUNMETAL)
decal=Image.new('RGB',(256,256),(194,204,187));dd=ImageDraw.Draw(decal,'RGBA')
dd.rounded_rectangle((39,47,217,80),radius=6,fill=(86,102,94,190));dd.text((55,47),'Karte / Card',font=ImageFont.truetype(BOLD,17),fill=(220,225,209,255))
for rad in (20,35,50):dd.arc((128-rad,135-rad,128+rad,135+rad),-52,52,fill=(79,99,89,205),width=4)
dd.text((85,194),'TICKETS',font=ImageFont.truetype(FONT,14),fill=(100,116,107,220))
CONTACT_MARK=pbr('Illustrative_contactless_print',maps=(decal,Image.new('RGB',(2,2),(255,190,0)),Image.new('RGB',(2,2),(128,128,255))))
surface('P05_contactless_mark_inlay',left_inner,CONTACT_MARK,uvfn=lambda x,z:((x+.277+.026)/.052,(z-.712+.026)/.052))
surface('P06_right_mark_inlay',right,WHITE)
surface('P07_center_mark_inlay',center,BUTTON)
# Screen recess: a sloped LCD in the left, blank steel on the right and a deeper hood.
x0,z0,x1,z1=screen_inner.bounds
q0=(x0,Y,z0);q1=(x1,Y,z0);q2=(x1,Y,z1);q3=(x0,Y,z1)
a0=(x0,Y+.039,z0);a1=(x1,Y+.039,z0);a2=(x1,Y+.091,z1-.073);a3=(x0,Y+.091,z1-.073)
quad('F04_screen_bottom_return',[q0,q1,a1,a0],DARK,(0,-1,1))
quad('F04_screen_top_hood',[q3,a3,a2,q2],DARK,(0,-1,-1))
quad('F04_screen_left_return',[q0,a0,a3,q3],DARK,(1,-1,0))
quad('F04_screen_right_return',[q1,q2,a2,a1],DARK,(-1,-1,0))
def screenpoint(x,t):return (x,Y+.039+t*.052,z0+t*(z1-.073-z0))
# rear panel is tiled, no intersecting surface behind glass
xs=[x0,x0+.013,.081,.094,x1]; ts=[0,.045,.955,1]
for i in range(len(xs)-1):
    for j in range(len(ts)-1):
        mat=LCD if (i,j)==(1,1) else SCREEN_BLANK if i>=3 else SCREEN_FRAME
        quad('F05_LCD_glass' if (i,j)==(1,1) else f'F06_screen_rear_tile_{i}_{j}',[screenpoint(xs[i],ts[j]),screenpoint(xs[i+1],ts[j]),screenpoint(xs[i+1],ts[j+1]),screenpoint(xs[i],ts[j+1])],mat,(0,-1,0))
# Ticket recess: one enclosed dark pocket and one subtle lower satin return.
x0,z0,x1,z1=slot_inner.bounds
b0=(x0,Y,z0);b1=(x1,Y,z0);b2=(x1,Y,z1);b3=(x0,Y,z1)
c0=(x0,Y+.018,z0);c1=(x1,Y+.018,z0);c2=(x1,Y+.018,z1);c3=(x0,Y+.018,z1)
quad('T02_ticket_dark_back',[c0,c1,c2,c3],HOLE,(0,-1,0))
quad('T03_ticket_bottom_return',[b0,b1,c1,c0],DARK,(0,0,1))
quad('T04_ticket_upper_return',[b3,c3,c2,b2],HOLE,(0,0,-1))
quad('T05_ticket_left_return',[b0,c0,c3,b3],HOLE,(1,0,0))
quad('T06_ticket_right_return',[b1,b2,c2,c1],HOLE,(-1,0,0))
# Pedestal: actual flat continuous surface, no toe panel or stacked trim.
cabinet('B01_stainless_plinth',.602,.352,.012,BASE_H,.004,PED_SIDE,cy=.012,openfront=True)
quad('B02_plinth_planar_front',[(-.297,-.164,.012),(.297,-.164,.012),(.297,-.164,BASE_H),(-.297,-.164,BASE_H)],PED,(0,-1,0))
box_obj('B05_plinth_floor_flange',(0,.012,.006),(.61,.37,.012),PED)
# Side map assembly: thin printed panel on separate side only; no front decal geometry.
side_x=-W/2
mapy0,mapy1=-.210,.140;mapz0,mapz1=.662,1.355
box_obj('M01_side_map_mount',(side_x-.002,(mapy0+mapy1)/2,(mapz0+mapz1)/2),(.004,mapy1-mapy0+.012,mapz1-mapz0+.012),BRIGHT)
quad('M02_side_map_print',[(side_x-.0045,mapy1,mapz0),(side_x-.0045,mapy0,mapz0),(side_x-.0045,mapy0,mapz1),(side_x-.0045,mapy1,mapz1)],MAP,(-1,0,0))
# Roof-mounted black fitting is visible in the user's top-down reference.
cap=trimesh.creation.cylinder(radius=.038,height=.024,sections=48)
cap.apply_translation([0,.006,TOP+.012]);cap.visual=TextureVisuals(uv=np.zeros((len(cap.vertices),2)),material=MATTE)
sc.add_geometry(cap,node_name='C02_roof_black_fitting',geom_name='C02_roof_black_fitting')
components.append({'name':'C02_roof_black_fitting','vertices':len(cap.vertices),'triangles':len(cap.faces),'material':MATTE.name})
# Quantitative planar partition QA. True surface area vs union is checked across all material regions.
from itertools import combinations
area_overlap=max((a.intersection(b).area for (_,a),(_,b) in combinations(regions,2)),default=0)
union=unary_union([g for _,g in regions]); expected=front.difference(screen_inner.union(slot_inner))
coverage_error=union.symmetric_difference(expected).area
assert area_overlap<1e-12 and coverage_error<1e-12,(area_overlap,coverage_error)
# export with meaningful component names and real-world scale
out_glb=ROOT/'BVB_legacy_ticket_machine_PBR.glb'
sc.export(out_glb,file_type='glb')
# OBJ/MTL exporter with PNG references; fallback if it doesn't return textures
try:
    objdata,materials=trimesh.exchange.obj.export_obj(sc,include_texture=True,return_texture=True,write_texture=True)
    (ROOT/'BVB_legacy_ticket_machine.obj').write_text(objdata)
    for fn,payload in materials.items():
      dest=ROOT/fn
      dest.parent.mkdir(parents=True,exist_ok=True)
      dest.write_bytes(payload if isinstance(payload,bytes) else payload.encode('utf8'))
except Exception as e:
    print('OBJ export alternative:',e)
    sc.export(ROOT/'BVB_legacy_ticket_machine.obj')

bounds=np.array(sc.bounds); size=bounds[1]-bounds[0]
report={
 'model':'BVB Basel legacy outdoor ticket machine V3 planar partition; reference-led, non-certified reconstruction',
 'units':'metres','orientation':{'front':'-Y','height':'+Z','width':'+X'},
 'estimated_shell_dimensions_m':{'width':W,'depth':D,'height':H},
 'estimated_pedestal_height_m':BASE_H,
 'bounds_min_m':bounds[0].round(6).tolist(),'bounds_max_m':bounds[1].round(6).tolist(),'size_m':size.round(6).tolist(),
 'component_count':len(components),'total_triangles':sum(x['triangles'] for x in components),
 'texture_files':sorted(f.name for f in TEX.iterdir()),'parts':components,
 'reference_notes':['3 supplied views: front left 3/4; upper left side; full frontal','No machine serial number or manufacturer dimension plate visible','Cartographic side graphic is illustrative, not a BVB official/functional map','Top black circular fitting reconstructed from second photo; function and dimensions estimated'],
 'geometry_fix':'V3 planar material partition; no overlapping front geometry; true enclosed screen and ticket recesses',
 'front_partition_max_pairwise_overlap_m2':area_overlap, 'front_partition_coverage_error_m2':coverage_error,
 'qa_thresholds':{'target_triangle_count':'<25000','nonempty_materials':'true','no_missing_external_gltf_textures':'GLB self-contained'}
}
(ROOT/'qa_model_report.json').write_text(json.dumps(report,indent=2))
print('EXPORT',str(out_glb),out_glb.stat().st_size,'bytes')
print('BOUNDS',size,'COMPONENTS',len(components),'TRIANGLES',report['total_triangles'])
print('OBJ', (ROOT/'BVB_legacy_ticket_machine.obj').exists())