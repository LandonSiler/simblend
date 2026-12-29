import sys,bpy,importlib
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); L=M.loads; V=importlib.import_module('bl_ext.user_default.flow_sim.loads_view'); bad=0
import math
def ok(n,c,*a):
    global bad
    print('  ok ' if c else ' BAD ',n,*a); bad+=not c
S=bpy.context.scene; G=9.80665
def clear():
    for o in list(S.objects): bpy.data.objects.remove(o)
def box(name,at,size,use,mass=0,mat=None):
    bpy.ops.mesh.primitive_cube_add(size=1,location=at); o=bpy.context.object; o.name=name; o.scale=size; bpy.context.view_layer.update()
    o.flow_load.use=use
    if mass: o.flow_load.mass=mass
    if mat: o.flow_load.material=mat
    return o
def run(): L.now['key']=None; return L.work(S)
def get(b,n): return next(p for p in b.solid if p.name==n)
# a board on the ground with a machine: held all along, nothing bends
for x in (0,.17,-.9,1.33):
    clear(); box('Board',(0,0,.1175),(3.66,.038,.235),'BEAM',mat='FIR'); box('Machine',(x,0,.235+.6),(1,1,1.2),'WEIGHT',1500)
    b=run(); p=get(b,'Board'); z=p.moves[:,2]; dips=sum(1 for i in range(1,len(z)-1) if z[i]<z[i-1]-1e-9 and z[i]<z[i+1]-1e-9); ok(f'board {x}',p.use<.15 and p.sag<1e-4 and b.sway<1e-4 and dips<=2,round(p.use,3),p.sag,dips,len(z)); ok('ground takes all',abs(b.stood/((1500+p.weight)*G)-1)<1e-3 and b.stood>0,b.stood); ok('nothing loose',not b.loose and not b.notes,b.loose,b.notes)
    ok('told','ground' in L.verdict(p,b)[1],L.verdict(p,b)); sp,co=L.skin(b,S); ok('nearly flat',-.012<float(sp[:,2].min()) and float(sp[:,2].max())<.247,sp[:,2].min(),sp[:,2].max()); e,_t=L.arrows(b,S); ok('few arrows',0<len(e)<=11*2*5*2,len(e))
last=p.shift
for soil in ('GRAVEL','SAND','CLAY','SOFT'):
    S.flow_loads.soil=soil; b=run(); q=get(b,'Board'); ok('softer sinks more '+soil,q.shift>last*1.2 and b.ok,q.shift,q.use); last=q.shift
S.flow_loads.soil='HARD'
# a weight beyond the end tips a board over its edge on a rock that only pushes
clear(); box('Rock',(0,0,.5),(2,.3,1),'SUPPORT'); box('Board',(.5,0,1.1),(4,.1,.2),'BEAM',mat='FIR'); box('Machine',(2.45,0,1.2+.1),(.1,.1,.2),'WEIGHT',3000); S.flow_loads.ground=False
b=run(); ok('it tips over',b.loose==['Board'],b.loose); bpy.data.objects['Machine'].flow_load.mass=.5; b=run(); ok('and stays when light',not b.loose,b.loose); S.flow_loads.ground=True
# overhang: a board on a wall-like support, free end of length a with a load: M = P a
clear(); s=box('Rock',(0,0,.5),(2,.3,1),'SUPPORT'); box('Board',(.5,0,1.1),(4,.1,.2),'BEAM'); box('Machine',(2.45,0,1.2+.1),(.1,.1,.2),'WEIGHT',30)
b=run(); p=get(b,'Board'); w=p.weight/4*G; want=30*G*1.45+w*1.5*1.5/2; got=float(abs(p.force[5]).max()) if abs(p.force[5]).max()>abs(p.force[4]).max() else float(abs(p.force[4]).max()); ok('overhang moment',0<got/want-1<.06,got,want); ok('held',not b.loose,b.loose); ok('free part is the overhang',abs(p.free-1.5)<.06,p.free)
# two boards that lie on each other, on two posts at the ends, under a machine: they bend together, no waves between points
clear()
for x in (-1.9,1.9): box('Post',(x,0,.5),(.1,.1,1),'SUPPORT')
box('Low',(0,0,1.05),(4,.1,.1),'BEAM'); box('High',(0,0,1.15),(4,.1,.1),'BEAM'); box('Machine',(.3,0,1.2+.4),(.7,.7,.8),'WEIGHT',300)
b=run(); a,c=get(b,'Low'),get(b,'High'); print('  ',a.at.round(3),c.at.round(3)); ok('same places',len(a.at)==len(c.at)); ok('bend together',abs(a.sag/c.sag-1)<.03,a.sag,c.sag); ok('balance',abs(b.stood+b.carried)<1e-3*b.stood,b.stood,b.carried,b.loose,b.notes,b.frame.react[list(b.frame.held)][:,2])
# a wide load is shared evenly by length: simple beam with q over all of it, M = q L^2 / 8
clear()
for x in (-2,2): box('Post',(x,0,.5),(.02,.1,1),'SUPPORT')
o=box('Beam',(0,0,1.05),(4,.1,.1),'BEAM'); o.flow_load.pinned=True; box('Pack',(0,0,1.35),(4,.1,.5),'WEIGHT',1000); S.flow_loads.own_weight=False
b=run(); p=get(b,'Beam'); m=float(max(abs(p.force[4]).max(),abs(p.force[5]).max())); ok('even load',abs(m/(1000*G*4/8)-1)<.03,m,1000*G*4/8); S.flow_loads.own_weight=True
print('BAD',bad)
