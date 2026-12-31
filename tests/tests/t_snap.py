"""Sizes that are sold, the searchable lists, and pieces that line up."""
import sys,bpy,importlib,math,random,numpy as np
from mathutils import Vector,Matrix,Euler
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; g=lambda n: importlib.import_module(P+'.'+n); L=g('loads'); V=g('loads_view'); K=g('stock'); F=g('forms'); N=g('snap'); fi=g('field'); cv=g('canvas'); ms=g('masses'); bad=0
C=bpy.context; S=C.scene; s=S.flow_loads; ft,inch=.3048,.0254
def ok(n,c,*a):
    global bad
    print('  ok ' if c else ' BAD ',n,*a); bad+=not c
def clear():
    for o in list(S.objects): bpy.data.objects.remove(o)
    S.cursor.location=(0,0,0)
def add(k,**m):
    old=set(S.objects); bpy.ops.flow_sim.load_add(kind=k,**m); C.view_layer.update(); return next(o for o in S.objects if o not in old)
def box(o):
    c=np.array([o.matrix_world@Vector(p) for p in o.bound_box]); return c.min(0),c.max(0)
def dims(o): C.view_layer.update(); return sorted(o.dimensions,reverse=True)
def only(*o):
    for q in S.objects: q.select_set(q in o)
    C.view_layer.objects.active=o[0]; C.view_layer.update()
# every size: its real measures, its weight, and what the simulation makes of it
for z in K.SIZES.values():
    if z.plf: ok('weight '+z.key,abs(K.area(z)*3.4028/z.plf-1)<.022,K.area(z)*3.4028,z.plf)
ok('a 2x4',K.SIZES['LUMBER:2x4'].dims==(1.5,3.5) and K.SIZES['LUMBER:2x12'].dims==(1.5,11.25)); s.place='CURSOR'; s.ground=True
for k in K.SIZES:
    clear(); o=add(k); z=K.SIZES[k]; b=L.work(S)
    p=b.solid[0] if b and b.solid else None; ok('made '+k,p and p.kind=='BEAM' and abs(p.shape.area/inch**2/K.area(z)-1)<.004 and L.stock_of(o)==z and not b.loose,p and p.kind,p and p.shape.area/inch**2,K.area(z),L.now['fault'])
s.place='FIT'
# any length, lying and standing
clear(); a=add('LUMBER:2x4',long=5.5*ft,up='STANDS'); ok('stands 5.5 ft',abs(a.dimensions.z-5.5*ft)<1e-4 and abs(box(a)[0][2])<1e-5,a.dimensions)
b=add('LUMBER:2x4',long=5.5*ft,up='STANDS'); ok('a second post beside it',abs(b.location.x-a.location.x)>1); only(a); c=add('LUMBER:2x6',long=20*ft,up='LIES')
ok('beam keeps its length',abs(dims(c)[0]-20*ft)<1e-4 and abs(box(c)[0][2]-box(a)[1][2])<1e-4,dims(c)); ok('flush with the first',min(abs(box(c)[0][0]-box(a)[0][0]),abs(box(c)[1][0]-box(a)[1][0]))<1e-4,box(a),box(c))
bpy.ops.flow_sim.load_add  # an unknown one is refused
try: r=bpy.ops.flow_sim.load_add(kind='LUMBER:9x9')
except RuntimeError as e: r={'CANCELLED'}
ok('unknown size',r=={'CANCELLED'})
# swapping keeps length, foot or underside, direction and material
random.seed(3)
for unit in (1,.01):
    S.unit_settings.scale_length=unit
    for k in ('LUMBER:2x4','LUMBER:4x4','W:W8x31','HSS:4x4x1/4','PIPE:2 in'):
        for up in ('LIES','STANDS'):
            clear(); o=add(k,long=7*ft,up=up); o.rotation_euler.z=.7; o.scale.x*=1.0; C.view_layer.update(); lo,hi=box(o); ax=o.matrix_world.to_3x3().col[0].copy()
            for n in ('LUMBER:2x10','W:W12x26','ALU:2x2x1/8','LUMBER:2x4','PIPE:4 in'):
                bpy.ops.flow_sim.load_swap(kind=n); C.view_layer.update(); l2,h2=box(o); z=K.SIZES[n]; d=dims(o)
                ok(f'swap {unit} {k} {up} {n}',abs(d[0]*unit-7*ft)<1e-4 and all(abs(d[i+1]*unit-w)<3e-4 for i,w in enumerate(sorted(K.span(z),reverse=True))) and abs(l2[2]-lo[2])*unit<1e-4 and L.stock_of(o)==z and o.flow_load.material==K.FAMILIES[z.family].material,d,l2,lo)
                if up=='LIES' and n in ('LUMBER:2x10','W:W12x26'): ok('deep side up',abs((h2[2]-l2[2])*unit-max(K.span(z)))<1e-3,h2[2]-l2[2])
S.unit_settings.scale_length=1
clear(); o=add('LUMBER:2x4',long=2); ok('name',o.name=='Lumber 2x4',o.name); o.flow_load.material='PINE'; bpy.ops.flow_sim.load_swap(kind='LUMBER:2x6'); ok('lumber stays pine, new name',o.flow_load.material=='PINE' and o.name=='Lumber 2x6',o.name)
o.flow_load.long_ft=9; C.view_layer.update(); ok('longer, same size',L.stock_of(o).key=='LUMBER:2x6'); bpy.ops.flow_sim.load_swap(kind='LUMBER:2x8'); ok('stretched one swaps',abs(dims(o)[0]-9*ft)<1e-4 and abs(dims(o)[1]-7.25*inch)<1e-4,dims(o))
o.scale.y*=2; C.view_layer.update(); ok('a size of its own',L.stock_of(o) is None); clear(); o=add('JOIST'); ok('cards know their size',L.stock_of(o).key=='LUMBER:2x10'); o.flow_load.stock=''; ok('old files too',L.stock_of(o).key=='LUMBER:2x10')
clear(); o=add('SLAB'); foot=box(o)[0][2]; V.click(C,'THICK',8); C.view_layer.update(); ok('thickness',abs(dims(o)[2]-8*inch)<1e-4 and abs(box(o)[0][2]-foot)<1e-5); only(o)
try: r=bpy.ops.flow_sim.load_swap(kind='LUMBER:2x4')
except RuntimeError: r={'CANCELLED'}
ok('no slab into a stud',r=={'CANCELLED'})
# ---- the lists
clear(); o=add('LUMBER:2x4',long=2); V.go('EDIT'); Reg=type('R',(),{'x':0,'y':0,'width':1700,'height':900})()
def page(size=(1100,800)):
    b,f,t=(cv.Canvas(1.0) for _ in range(3)); V._forms(b,f,(0,0,*size),1.0,Reg,'ONE',V._edit_plans(o,None,s.metric)); V.form.overlay(t); return f,t
pl=V._edit_plans(o,None,False); ok('three panels',[t[0] for t in pl if t[0]!='What it costs']==['Material and Size','What It Carries','In the Structure'],[t[0] for t in pl])
f,t=page(); ok('closed',not t.spots and {('DROP','material'),('DROP','stock'),('DROP',('ONE','use'))}<={(q[4],q[5]) for q in f.spots})
V.click(C,'DROP','material'); 
for size in ((1100,800),(700,300),(500,190),(500,420)):
    f,t=page(size); hit={(q[4],q[5]) for q in t.spots}; ok(f'open {size}',sum(q[4]=='MATERIAL' for q in t.spots)>=1 and all(q[1]>=-1 and q[3]<=size[1]+1 for q in t.spots),[(q[1],q[3]) for q in t.spots][:1])
seen=set(); F.drops['at']=0
for k in range(30): f,t=page((500,300)); seen|={q[5] for q in t.spots if q[4]=='MATERIAL'}; F.drops['at']+=1
ok('the wheel reaches all',seen==set(ms.ORDER)|{'PLA','PETG','PLANT'},seen); ok('wheel over it only',V.form.wheel(t,(t.spots[0][0]+5,t.spots[0][1]+5),1) and not V.form.wheel(t,(-50,-50),1))
fi.now['text']='steel tube'; f,t=page(); ok('search',[q[5] for q in t.spots if q[4]=='MATERIAL']==['HSS'],[q[5] for q in t.spots]); fi.now['text']='garage qq'; f,t=page(); ok('nothing found',[q[4] for q in t.spots]==['LIST'])
fi.now['text']='alum'; page(); fi.now['done']('alum'); ok('Enter takes the first',o.flow_load.material=='ALUMINIUM' and F.drops['open'] is None and fi.now['key'] is None and abs(o.color[0]-ms.MATERIALS['ALUMINIUM'].color[0])<1e-5,o.flow_load.material)
V.click(C,'DROP','stock'); page(); fi.now['text']='2x12'; page(); fi.now['done']('2x12'); C.view_layer.update(); ok('size by typing',L.stock_of(o).key=='LUMBER:2x12',o.name)
V.click(C,'DROP','material'); V.click(C,'LIST','material'); ok('beside a choice it stays',F.drops['open']=='material'); V.click(C,'DROP',('ONE','use')); ok('another list',F.drops['open']==('ONE','use')); page(); V.click(C,'PICK',('ONE','use','BEAM')); ok('picked and closed',o.flow_load.use=='BEAM' and F.drops['open'] is None)
V.click(C,'DROP','material'); V.go('NEW'); ok('leaving closes it',F.drops['open'] is None and fi.now['key'] is None); V.click(C,'STOCK_NEW','PIPE:3 in'); ok('a family brings its length',s.stock_stands and abs(s.stock_long-10*ft)<1e-5); V.click(C,'STOCK_NEW','PIPE:4 in'); V.click(C,'STOCK_LONG',4); old=set(S.objects); V.click(C,'STOCK_ADD',''); C.view_layer.update(); new=[q for q in S.objects if q not in old]; ok('added',len(new)==1 and abs(dims(new[0])[0]-4*ft)<1e-4 and L.stock_of(new[0]).key=='PIPE:4 in',new)
for metric in (False,True):
    s.metric=metric
    for size in ((1700,900),(620,300)): b,f=cv.Canvas(1.0),cv.Canvas(1.0); V.now['cards']=0; V._shelf(b,f,(0,0,*size),1.0,Reg); ok('add page',any(q[4]=='DROP' for q in f.spots) and V.now['far']>0)
s.metric=False
# ---- lining up
def snap(o,at,turn=(0,0,0)):
    o.location=at; o.rotation_euler=turn; C.view_layer.update(); r=N.settle(C,[o]); C.view_layer.update(); return r
clear(); s.snap=True; s.place='CURSOR'; w=add('SLAB'); S.cursor.location=(0,0,2); o=add('LUMBER:4x4',long=1,up='STANDS'); lo,hi=box(w)
snap(o,(0.3,0.4,hi[2]+.5+.06)); ok('face to face',abs(box(o)[0][2]-hi[2])<1e-5 and abs(o.location.x-.3)<1e-5,box(o)[0],hi)
snap(o,(hi[0]-.0445-.05,0.4,hi[2]+.5-.04)); ok('edges in line',abs(box(o)[0][2]-hi[2])<1e-5 and abs(box(o)[1][0]-hi[0])<1e-5 and abs(o.location.y-.4)<1e-5,box(o),hi)
snap(o,(hi[0]-.0445+.05,hi[1]-.0445-.07,hi[2]+.5+.04)); ok('corners meet',np.abs(box(o)[1][:2]-hi[:2]).max()<1e-5 and abs(box(o)[0][2]-hi[2])<1e-5,box(o),hi); ok('again changes nothing',not N.settle(C,[o]))
at=o.location.copy(); ok('far away nothing',not snap(o,(20,20,5)))
o.scale=(1,1,1); snap(o,(20,20,.5+.05)); ok('the ground too',abs(box(o)[0][2])<1e-5,box(o)[0])
e=Euler((.4,.3,.5)); o.rotation_euler=e; o.location=(0,0,0); C.view_layer.update(); near=min((o.matrix_world@v.co for v in o.data.vertices),key=lambda p:p.z); goal=Vector((hi[0],hi[1],hi[2])); snap(o,goal-near+Vector((.03,.02,.05)),e); ok('a turned one by its corner',min((o.matrix_world@v.co-goal).length for v in o.data.vertices)<1e-5,min((o.matrix_world@v.co-goal).length for v in o.data.vertices))
o.rotation_euler=(0,0,0); o.lock_location[2]=True; snap(o,(hi[0]-.0445-.05,0.4,hi[2]+.5+.04)); ok('a locked direction stays',abs(o.location.z-(hi[2]+.54))<1e-6 and abs(box(o)[1][0]-hi[0])<1e-5,o.location); o.lock_location[2]=False
clear(); S.unit_settings.scale_length=.01; S.cursor.location=(0,0,0); w=add('SLAB'); o=add('LUMBER:4x4',long=1,up='STANDS'); hi=box(w)[1]; snap(o,(30,40,hi[2]+50+6)); ok('in cm',abs(box(o)[0][2]-hi[2])<1e-3,box(o)[0],hi); S.unit_settings.scale_length=1
clear(); S.cursor.location=(0,0,0); a=add('LUMBER:4x4',long=1.2,up='STANDS'); S.cursor.location=(2,0,0); b=add('LUMBER:4x4',long=1.2,up='STANDS'); s.snap=False; o=add('LUMBER:2x10',long=2.5,up='LIES'); s.snap=True
snap(o,(1.42,.0262,1.2924)); ok('a beam stays on both posts',abs(box(o)[0][2]-1.2)<1e-5 and abs(abs(o.location.y)-.0254)<1e-4,o.location)
# a group stays together, children come along
clear(); S.cursor.location=(0,0,0); w=add('SLAB'); a=add('LUMBER:4x4',long=1,up='STANDS'); b=add('LUMBER:4x4',long=1,up='STANDS'); hi=box(w)[1]; a.location=(0,0,hi[2]+.55); b.location=(1,0,hi[2]+.55); C.view_layer.update(); b.parent=a; b.matrix_parent_inverse=a.matrix_world.inverted(); C.view_layer.update()
N.settle(C,[a,b]); C.view_layer.update(); ok('a group',abs(box(a)[0][2]-hi[2])<1e-5 and abs(box(b)[0][2]-hi[2])<1e-5 and abs(b.matrix_world.translation.x-1)<1e-5,a.location,b.matrix_world.translation)
# moves of the user: watched while under way, then done, or left alone when called off
clear(); w=add('SLAB'); o=add('LUMBER:4x4',long=1,up='STANDS'); o.location=(0,0,3); only(o); on=[False]; N.dragging=lambda: on[0]; dg=C.evaluated_depsgraph_get(); hi=box(w)[1]
def follow(z): o.location.z=z; o.update_tag(); C.view_layer.update()
N.rest(S); on[0]=True; o.location.z=hi[2]+.56; C.view_layer.update(); N.now.update(on=True,names={o.name},start={o.name:N.now['rest'][o.name]},shapes={}); N._watch(); ok('shown, not moved',N.now['hint'] and N.now['hint']['text']=='Face to face' and abs(o.location.z-hi[2]-.56)<1e-6,N.now['hint'] and N.now['hint']['text'])
on[0]=False; r=N._watch(); C.view_layer.update(); ok('done when let go',r is None and abs(box(o)[0][2]-hi[2])<1e-5 and N.now['hint'] is None and not N.now['on'],box(o)[0])
o.location.z=hi[2]+.56; C.view_layer.update(); N.rest(S); N.now.update(on=True,names={o.name},start={o.name:N.now['rest'][o.name]}); N._watch(); C.view_layer.update(); ok('called off, left alone',abs(o.location.z-hi[2]-.56)<1e-6)
import time
for k in range(200): q=L.bar(C,'W:W12x26',Vector((k%20*1.0,k//20*3.0,1+.01*k)))
C.view_layer.update(); t=time.perf_counter(); N.now['shapes']={}; N._find(S,[o]); a=time.perf_counter()-t; t=time.perf_counter(); [N._find(S,[o]) for _ in range(10)]; print('  time first',round(a*1000,1),'then',round((time.perf_counter()-t)*100,1),'ms')
clear(); S.flow_loads.snap=False
print('BAD',bad)
