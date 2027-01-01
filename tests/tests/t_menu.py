import sys,bpy,importlib
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; M=importlib.import_module(P); L=M.loads; V=importlib.import_module(P+'.loads_view'); G=importlib.import_module(P+'.guide'); E=importlib.import_module(P+'.extend_view'); bad=0
def ok(n,c,*a):
    global bad
    print('  ok ' if c else ' BAD ',n,*a); bad+=not c
C=bpy.context; S=C.scene
def clear():
    for o in list(S.objects): bpy.data.objects.remove(o)
def add(k):
    old=set(S.objects); bpy.ops.flow_sim.load_add(kind=k); C.view_layer.update(); return next(o for o in S.objects if o not in old)
def ends(o):
    c=[o.matrix_world@__import__('mathutils').Vector(p) for p in o.bound_box]; return [min(p[i] for p in c) for i in range(3)],[max(p[i] for p in c) for i in range(3)]
# pieces that fit themselves together
clear(); a=add('W8'); b=add('W8'); c=add('W12')
ok('apart',abs(a.location.x-b.location.x)>3,a.location.x,b.location.x); ok('beam on columns',abs(ends(c)[0][2]-ends(a)[1][2])<2e-3,ends(c)[0][2],ends(a)[1][2])
r=L.work(S); ok('one structure',r.ok and not r.loose and len(r.solid)==3,L.now['fault'])
for first,below in (('W12',2),('CONCRETE_SLAB',4)):
    key=first if first in L.PROFILES else next(k for k,v in L.FLATS.items() if 'Slab' in v[0]); clear(); top=add(key); top.location.z+=3; C.view_layer.update()
    top.select_set(True); C.view_layer.objects.active=top
    cols=[add('W8') for _ in range(below)]; r=L.work(S)
    ok(first+' on its columns',r.ok and not r.loose and all(abs(ends(k)[1][2]-ends(top)[0][2])<3e-3 for k in cols),L.now['fault'],r.loose,[tuple(round(v,2) for v in k.location) for k in cols])
    ok(first+' columns apart',len({(round(k.location.x,1),round(k.location.y,1)) for k in cols})==below); ok(first+' foot on ground',all(abs(ends(k)[0][2])<3e-3 for k in cols))
    w=add('WEIGHT') if (C.view_layer.objects.active==top) else None
    if w: ok(first+' weight on top',abs(ends(w)[0][2]-ends(top)[1][2])<3e-3); r=L.work(S); ok('weight carried',any('Weight' in str(x) for x in L.now['loads'][0]) and r.ok,L.now['loads'][0])
S.unit_settings.scale_length=.01; clear(); a=add('W8'); b=add('W8'); c=add('W12'); r=L.work(S); ok('in cm',r.ok and not r.loose and a.dimensions.z>300,a.dimensions.z); S.unit_settings.scale_length=1
# all kinds, each onto the last, never fail
clear()
for k in (*(q for q in L.PROFILES if ':' not in q),*L.FLATS,'WEIGHT','PUSH'): add(k)
ok('all kinds',L.work(S) is not None and L.now['fault'] in (None,''),L.now['fault'])
# sizes
clear(); a=add('W8'); f=a.flow_load; foot=ends(a)[0][2]; f.long_ft=14; C.view_layer.update(); ok('longer',abs(a.dimensions.z-14*.3048)<1e-3 and abs(f.long_ft-14)<1e-3 and abs(f.long_m-4.2672)<1e-3,a.dimensions.z); ok('keeps its foot',abs(ends(a)[0][2]-foot)<1e-3,ends(a)[0][2])
# the page's own buttons
V.now['clock']=5.0
V.go('EDIT'); ok('page',V.now['view']=='EDIT'); n=len(S.objects)
V.click(C,'COPY',""); ok('duplicate',len(S.objects)==n+1 and C.object!=a and abs(C.object.dimensions.z-a.dimensions.z)<1e-4)
twin=C.object; V.click(C,'OUT',""); ok('left out',twin.flow_load.use=='NONE'); V.click(C,'USE',""); ok('back in',twin.flow_load.use=='AUTO',twin.flow_load.use)
V.click(C,'DELETE',""); ok('deleted',len(S.objects)==n)
V.click(C,'PLACE',""); ok('to the cursor',S.flow_loads.place=='CURSOR'); V.click(C,'PLACE',""); ok('fits again',S.flow_loads.place=='FIT')
V.click(C,'EXAMPLE','FRAME'); ok('example',len(S.objects)>9)
for v in ('NEW','SETUP','RESULT'):
    try: V.click(C,'VIEW',v); print('  view',v,V.now['view'])
    except Exception as e: ok('view '+v,False,e)
clear(); C.view_layer.update()
try: V.click(C,'COPY',""); V.click(C,'DELETE',""); V.click(C,'USE',""); ok('nothing selected',True)
except Exception as e: ok('nothing selected',False,e)
# tabs
ids=[t[0].split('.')[1] for t in G.tabs()]; ok('tabs',ids==['home','network','electric','chemistry','structure','modules','extensions'],ids); ok('three views',len(G.electric())==4)
every=[k for t in G.tabs() for k in t[2]]; ok('each editor once',len(every)==len(set(every))==10,every)
for w in range(250,2400,10):
    for k in every:
        first,more=G.split(w,k)
        if not any(k in t[2] for t in first) or len(first)+len(more)!=7: ok('split',False,w,k)
ok('split wide',len(G.split(1900,every[0])[0])==7); ok('views in the bar',G.roomy(1900,G.electric()[0][2]) and not G.roomy(900,G.electric()[0][2]) and not G.roomy(1900,V.EDITOR))
ok('label',bpy.ops.flow_sim.extensions.get_rna_type().name=='Sim Config',bpy.ops.flow_sim.extensions.get_rna_type().name)
print('BAD',bad)
