# Stacked frames with a load at one end: what touches is held, whatever the weight, and what really tips is still found
import sys,bpy,importlib,itertools
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; g=lambda n: importlib.import_module(P+'.'+n); L=g('loads'); C=bpy.context; S=C.scene
from mathutils import Vector
bad=0
def ok(what,yes,more=''):
    global bad; bad+=not yes
    if not yes: print('  NO  ',what,more)
f=.3048
def frame(kg,prof='JOIST',long=12,tall=4,levels=2,ex=.03,dy=0,out=0,dx=0):
    for o in list(S.objects): bpy.data.objects.remove(o)
    B=lambda n,l,x,y,z,st: L.bar(C,prof,Vector((x,y,z)),l*f,n,stands=st)
    b=B('low',long,0,0,0,False); d=b.dimensions.z; w=.235 if prof=='JOIST' else d; b.location.z=d/2; X=long/2*f-w/2; z=d
    for k in range(levels):
        for n,x in (('L',-X),('R',X)): B(f'post{n}{k}',tall,x+(ex if n=='L' else -ex)*(k%2==0),dy,z+tall/2*f,True)
        z+=tall*f
        if k<levels-1: B(f'mid{k}',long,0,0,z+d/2,False); z+=d
    w=L.flat(C,(.6,.6,.6),None,Vector((X+dx,0,z+.3)),'W','WEIGHT'); w.flow_load.mass=kg
    C.view_layer.update(); return L.work(S)
n=0
for soil in ('HARD','SAND','SOFT'):
    S.flow_loads.soil=soil
    for kg,ex in itertools.product((100,700,2300,5000,12000),(0,.03)):
        b=frame(kg,ex=ex); n+=1; ok(f'{soil} {kg} {ex}',not b.loose and abs(b.stood+b.carried)<1e-3*abs(b.carried),(b.loose,b.stood,b.carried))
S.flow_loads.soil='HARD'
for kw in (dict(long=20,tall=8),dict(levels=3),dict(levels=4,tall=8),dict(long=6,tall=2),dict(dy=.03),dict(prof='LUMBER:2x4'),dict(prof='LUMBER:4x4'),dict(prof='LUMBER:2x10')):
    for kg in (300,3000,30000):
        b=frame(kg,**kw); n+=1; ok(f'{kw} {kg}',not b.loose and abs(b.stood+b.carried)<1e-3*abs(b.carried),(b.loose,b.stood,b.carried))
print('frames',n)
# the load past the end of a board on a block: it tips when heavy
for kg,tips in ((1,False),(3000,True)):
    for o in list(S.objects): bpy.data.objects.remove(o)
    L.bar(C,'JOIST',Vector((0,0,.1175)),12*f,'low')
    a=L.bar(C,'JOIST',Vector((0,0,.3525)),24*f,'arm'); w=L.flat(C,(.2,.2,.2),None,Vector((12*f-.1,0,.57)),'W','WEIGHT'); w.flow_load.mass=kg; C.view_layer.update()
    b=L.work(S); print('  arm',kg,b.loose,round(b.stood),round(b.carried)); ok(f'tips {kg}',bool(b.loose)==tips,b.loose); ok('says so',not tips or 'tip over' in L.verdict(b.solid[1],b)[1])
# a short 2x10 is a post, not a wall, and so it is checked for buckling
b=frame(1000,prof='LUMBER:2x10'); ok('posts are columns',{p.word for p in b.solid if p.name.startswith('post')}=={'Column'},[(p.name,p.kind) for p in b.solid]); print('buckles at',b.factor)
# a board in the air, and one that would tip: each says why
for o in list(S.objects): bpy.data.objects.remove(o)
L.bar(C,'LUMBER:2x10',Vector((0,0,.1175)),12*f,'low'); L.bar(C,'LUMBER:2x10',Vector((0,0,3)),12*f,'high'); C.view_layer.update(); b=L.work(S)
ok('in the air',b.loose==['high'] and 'touch a column' in L.verdict(b.solid[1],b)[1],b.loose)
# a post nearly on top of another: the load goes straight through the beam between them, but a post half way out is still counted
b=frame(1000,prof='LUMBER:2x10'); m=next(p for p in b.solid if p.name=='mid0'); print('through',round(m.slide_use,3)); ok('straight through',m.slide_use<.3,m.slide_use)
b=frame(1000,prof='LUMBER:2x10',ex=.4); m=next(p for p in b.solid if p.name=='mid0'); print('beside',round(m.slide_use,3)); ok('beside is counted',m.slide_use>1,m.slide_use)
print('BAD',bad)
