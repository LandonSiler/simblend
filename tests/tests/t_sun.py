import bpy,sys,importlib,math,time,numpy as np
from mathutils import Vector, Matrix, Euler
Z=sys.argv[-1]
bpy.ops.extensions.package_install_files(filepath=Z,repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; C=bpy.context; sun=M.sun
bad=0
def ok(c,t):
    global bad
    if not c: bad+=1; print('FAIL',t)
def near(a,b,t,tol=.03):
    ok(abs(a-b)<=tol*max(abs(b),.01),(t,a,b)); print(t,round(a,4),'want',round(b,4))
def plane(name,size,at,rot=(0,0,0)):
    me=bpy.data.meshes.new(name); h=[s/2 for s in size]; import itertools
    v=[(x*h[0],y*h[1],z*h[2]) for x in(-1,1) for y in(-1,1) for z in(-1,1)]
    me.from_pydata(v,[],[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]); o=bpy.data.objects.new(name,me); C.scene.collection.objects.link(o); o.location=at; o.rotation_euler=rot; return o
def lamp(kind,at,rot=(0,0,0),**k):
    d=bpy.data.lights.new(kind,kind); 
    for a,b in k.items(): setattr(d,a,b)
    o=bpy.data.objects.new(kind,d); C.scene.collection.objects.link(o); o.location=at; o.rotation_euler=rot; return o
def fresh():
    bpy.ops.wm.read_homefile(use_empty=True); S=C.scene
    p=plane('Panel',(2,1,.02),(0,0,1)); p.flow_part.role='SOLAR'; p.flow_part.use_world=True
    l=plane('Lamp',(.2,.2,.2),(1.1,0,1)); l.flow_part.role='LOAD'; l.flow_part.volts=36; l.flow_part.watts=100; return S,p
def share(f=1):
    C.view_layer.update(); sun.look_again(); return sun.light(C.scene,bpy.data.objects['Panel'],f)
S,p=fresh(); ok(share().share==0,'dark')
s=lamp('SUN',(0,0,5),energy=1); near(share().share,1,'sun straight'); print(share())
s.rotation_euler=(math.radians(60),0,0); near(share().share,.5+.02*2/2*math.sin(math.radians(60)),'sun 60')
s.rotation_euler=(0,0,0); s.data.energy=3; near(share().share,3,'sun 3')
S.flow_net.full_sun=3; near(share().share,1,'full sun 3'); S.flow_net.full_sun=1; s.data.energy=1
r=plane('Roof',(1,3,.1),(-.5,0,2)); near(share().share,.5,'half shade',.06)
r.hide_render=True; near(share().share,1,'roof hidden'); r.hide_render=False; r.visible_shadow=False; near(share().share,1,'no shadow'); r.location.x=9; r.visible_shadow=True; near(share().share,1,'roof away')
s.data.energy=0; pt=lamp('POINT',(0,0,11),energy=4*math.pi*100); near(share().share,1,'point 10 m',.02)
pt.data.energy=0; sp=lamp('SPOT',(0,0,11),energy=4*math.pi*100,spot_size=math.radians(30),spot_blend=0); near(share().share,1,'spot',.02); sp.rotation_euler=(math.pi/2,0,0); ok(share().share==0,'spot away'); sp.data.energy=0
ar=lamp('AREA',(0,0,11),energy=math.pi*100,size=1); near(share().share,1,'area',.03); ar.data.energy=0
w=bpy.data.worlds.new('w'); S.world=w
if not w.node_tree: w.use_nodes=True
bg=[n for n in w.node_tree.nodes if n.type=='BACKGROUND']; print([n.type for n in w.node_tree.nodes])
bg=bg[0]; bg.inputs[0].default_value=(1,1,1,1); bg.inputs[1].default_value=1/math.pi; near(share().share,1,'world',.03)
r.scale=(10,10,1); r.location=(0,0,1.2); near(share().share,.5,'world covered',.12); r.location=(0,0,50); r.scale=(1,1,1)
sky=w.node_tree.nodes.new('ShaderNodeTexSky'); 
if bpy.app.version<(5,): sky.sky_type='NISHITA'
w.node_tree.links.new(sky.outputs[0],bg.inputs[0]); 
for el in (90,45,20,5,-5): sky.sun_elevation=math.radians(el); a=share(); print('sky',el,round(a.share,3),[round(x,2) for x in a.way],a.sources)
img=bpy.data.images.new('e',64,32,float_buffer=True); px=np.zeros((32,64,4),np.float32); px[16:]=1; img.pixels.foreach_set(px.ravel()); en=w.node_tree.nodes.new('ShaderNodeTexEnvironment'); en.image=img; w.node_tree.links.new(en.outputs[0],bg.inputs[0]); near(share().share,.5,'env upper half',.05)
bg.inputs[1].default_value=0
# animation
s.data.energy=1; p.rotation_mode='XYZ'
p.rotation_euler=(0,0,0); p.keyframe_insert('rotation_euler',frame=1); p.rotation_euler=(math.radians(90),0,0); p.keyframe_insert('rotation_euler',frame=101)
em=bpy.data.objects.new('E',None); S.collection.objects.link(em); em.scale=(1,1,1); p.parent=em; em.rotation_euler=(0,0,0); em.keyframe_insert('rotation_euler',frame=1); em.rotation_euler=(math.radians(-20),0,.5); em.keyframe_insert('rotation_euler',frame=101)
S.frame_set(1); C.view_layer.update(); sun.look_again(); t0=time.perf_counter(); mine=[share(f).share for f in ()]; v=sun.view(S)
mine=[]; 
for f in range(1,102,20): mine.append(v.light(p,f)); 
print('ms per frame',(time.perf_counter()-t0)*1000/6)
for f,a in zip(range(1,102,20),mine):
    S.frame_set(f); C.view_layer.update(); m=np.array(sun._Then(f).matrix(p)); ok(np.allclose(m,np.array(p.matrix_world),atol=1e-4),('matrix',f)); b=sun.View(S)._add_up(p,sun._Then(None)); near(a.share,b.share,'frame %d'%f)
S.frame_set(1)
# through the network
S.flow_net.frames=100; S.frame_end=101;
l=bpy.data.objects['Lamp'].flow_part.links.add(); l.target=p
bpy.ops.flow_sim.run(); n=S.flow_net; t=M.display.table_of(n.electric_field)[0]; k=list(n.electric_field['flow_part_names']).index('Panel'); c=M.model.COLUMNS.index
print(t[::20,k,c('light')],t[::20,k,c('flow')],t[::20,k,c('fill')]); print(M.display.lines_for(n.electric_field,'Panel',1),M.display.lines_for(n.electric_field,'Panel',100),n.warnings)
near(t[60,k,c('light')],sun.light(S,p,61).share,'table light')
lo=n.electric_carriers; dg=C.evaluated_depsgraph_get()
import collections
print(collections.Counter((i.object.name,tuple(m and m.name for m in i.object.data.materials)) for i in dg.object_instances if i.is_instance)); print([a.name for a in lo.data.attributes], collections.Counter(np.array([x.value for x in lo.data.attributes['look_kind'].data]).tolist()))
def count(f):
    S.frame_set(f); dg=C.evaluated_depsgraph_get(); return sum(any(m and 'Light' in m.name for m in i.object.data.materials) for i in dg.object_instances if i.is_instance and i.object.type=='MESH')
for f in (1,51,100): print('photons',f,count(f),t[f-1,k,c('light')])
S.frame_set(51); dg=C.evaluated_depsgraph_get(); pts=[np.array(i.matrix_world.translation) for i in dg.object_instances if i.is_instance and any(m and 'Light' in m.name for m in i.object.data.materials)]
inv=np.array(p.matrix_world.inverted()); loc=np.array([inv[:3,:3]@q+inv[:3,3] for q in pts]); print('local z range',loc[:,2].min(),loc[:,2].max()); ok(loc[:,2].min()>-.02,'photons follow the panel')
p.flow_part.use_world=False; S.frame_set(1)
for v,want in ((300,1),(100,1),(50,.5),(2,.02),(0,0)):
    p.flow_part.sunlight=v; bpy.ops.flow_sim.run(); lo=n.electric_carriers; got=count(1); t=M.display.table_of(n.electric_field)[0]; print(v,'photons',got,t[0,k,c('light')],t[0,k,c('fill')],t[0,k,c('watts')],n.warnings)
    if v==100: base=got
    if v==300: b3=got
ok(b3==base,'cap')
print('BAD',bad)
for size in ((2,1.2,.08),(1.7,1.0,.07)):
    S,p=fresh(); bpy.data.objects.remove(p); q=X.model(C,'Panel','SOLAR',(0,0,1),size); q.flow_part.use_world=True; lamp('SUN',(0,0,5),energy=1); near(share().share,1,'simple model',.08)
S,p=fresh(); bpy.data.objects.remove(p); bpy.ops.mesh.primitive_uv_sphere_add(segments=64,ring_count=32,location=(0,0,2)); q=C.object; q.name='Panel'; q.flow_part.role='SOLAR'; q.flow_part.use_world=True; lamp('SUN',(0,0,5),(1,0,0),energy=1); t0=time.perf_counter(); near(share().share,1,'sphere',.08); print('s',time.perf_counter()-t0)
print('BAD',bad)
