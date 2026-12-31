# The assistant can see any object: places, sizes, corners, and what touches what
import sys,bpy,importlib,json,math,time
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; g=lambda n: importlib.import_module(P+'.'+n); L=g('loads'); A=g('api'); C=bpy.context; S=C.scene
from mathutils import Vector
bad=0
def ok(what,yes,more=''):
    global bad; bad+=not yes; print('  ok  ' if yes else '  NO  ',what,'' if yes else more)
for o in list(S.objects): bpy.data.objects.remove(o)
def cube(name,at,size,turn=(0,0,0)):
    bpy.ops.mesh.primitive_cube_add(size=1,location=at,rotation=turn); o=C.object; o.name=name; o.scale=size; return o
f=.3048
low=L.bar(C,'LUMBER:2x10',Vector((0,0,.11747)),12*f,'low'); d=low.dimensions.z; low.location.z=d/2
a=L.bar(C,'LUMBER:2x10',Vector((-1.6,0,d+2*f)),4*f,'flush',stands=True); b=L.bar(C,'LUMBER:2x10',Vector((1.6,0,d+2*f+.003)),4*f,'gap 3',stands=True)
c=L.bar(C,'LUMBER:2x10',Vector((0,.05,d+2*f)),4*f,'aside',stands=True); e=L.bar(C,'LUMBER:2x10',Vector((.8,0,d+2*f-.004)),4*f,'sunk',stands=True)
cube('far',(9,9,9),(1,1,1)); bpy.ops.object.light_add(location=(1,2,3)); C.view_layer.update()
o=A.look(); print(json.dumps(o)[:900]); by={r['name']:r for r in o['objects']}
ok('all there',o['count']==7,o['count']); ok('size',[round(v,3) for v in by['low']['size']]==[3.658,.038,.235],by['low']); ok('role','FIR' in by['low']['is']); ok('selected',o['active']==C.object.name)
n=A.look(near=.05)['near']; print(json.dumps(n)); pr={frozenset((p['a'],p['b'])):p for p in n['pairs']}
q=lambda x,y='low': pr.get(frozenset((x,y)),{})
ok('flush touches',q('flush').get('state')=='touch',q('flush')); ok('gap of 3 mm',abs(q('gap 3').get('gap_mm',0)-3)<.02 and abs(abs(q('gap 3')['way'][2])-1)<.01,q('gap 3'))
ok('beside, 11.9 mm in depth',abs(q('aside').get('gap_mm',0)-11.9)<.1 and abs(abs(q('aside')['way'][1])-1)<.01,q('aside')); ok('sunk 4 mm',q('sunk').get('state')=='overlap' and abs(q('sunk')['deep_mm']-4)<.02,q('sunk')); ok('alone','far' in n['nothing_near'])
r=A.look(['low'])['objects'][0]; ok('corners',len(r['corners'])==8 and abs(max(c[2] for c in r['corners'])-d)<1e-3,r)
try: A.look(['lo']); ok('says it',False)
except A.SpecError as err: ok('says it','low' in err.problems[0],err.problems)
# crossed sticks: the closest points are in the middle of edges
for x in list(S.objects): bpy.data.objects.remove(x)
cube('x',(0,0,0),(4,.1,.1),(math.radians(45),0,0)); cube('y',(0,0,.2),(.1,4,.1),(0,math.radians(45),0)); C.view_layer.update(); n=A.look(near=.2)['near']['pairs']; ok('crossed',len(n)==1 and abs(n[0]['gap_mm']-(200-100*math.sqrt(2)))<.1,n)
bpy.ops.mesh.primitive_uv_sphere_add(radius=.5,location=(5,0,0)); C.object.name='ball'; bpy.ops.mesh.primitive_uv_sphere_add(radius=.5,location=(6.02,0,0)); C.object.name='ball2'; cube('in ball',(5,0,0),(.1,.1,.1)); S.unit_settings.scale_length=1; C.view_layer.update()
n={frozenset((p['a'],p['b'])):p for p in A.look(near=.5)['near']['pairs']}; print(n); ok('balls',abs(n[frozenset(('ball','ball2'))]['gap_mm']-20)<.5); ok('inside','inside' in n[frozenset(('ball','in ball'))]['state'])
# speed and length with many objects
for x in list(S.objects): bpy.data.objects.remove(x)
m=bpy.data.meshes.new('m'); m.from_pydata([(x,y,z) for x in(0,1) for y in(0,1) for z in(0,1)],[],[(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)])
for k in range(1500): x=bpy.data.objects.new(f'B{k}',m); x.location=(k%10,k//10%10,k//100); S.collection.objects.link(x)
C.view_layer.update(); t=time.time(); o=A.look(); t1=time.time(); n=A.look(near=.01)['near']; t2=time.time(); print('1500 objects',round(t1-t,2),'s',len(json.dumps(o)),'letters; neighbors',round(t2-t1,2),'s',len(n['pairs'])); ok('cut into parts','start 150' in o['more'] and 'more' in n and t2-t<6,(t2-t))
ok('found',A.look(find='B77')['count']==11)
# the tool, and the way in for an app with older tools
X=g('extend'); X.switch('flow_ai',True); W=g('extensions.flow_ai.tools')
def use(name,**v):
    j=W.submit(W.Job(name,v,'OUTSIDE')); W.step(); return j
j=use('look',names=['B7'],near=.01); ok('tool',not j.bad and '"corners"' in j.text and '"touch"' in j.text,j.text[:300])
j=use('look',names=['B7x']); ok('tool says it',j.bad and 'Did you mean' in j.text,j.text)
for w,h in (('scene','"count":1500'),('scene B77','"count":11'),('object B7','"corners"'),('near B7+B8','"touch"'),('structure','found')): j=use('describe',what=w); ok(w,not j.bad and h in j.text,j.text[:200])
j=use('describe',what='LED'); ok('LED still','"LED"' in j.text)
print('BAD',bad)
