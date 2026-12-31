import sys,bpy,importlib,time
bpy.ops.wm.read_factory_settings(use_empty=True) if False else None
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); L=M.loads; bad=0
def ok(n,c,*a):
    global bad
    print('  ok ' if c else ' BAD ',n,*a); bad+=not c
C=bpy.context; S=C.scene
for o in list(S.objects): bpy.data.objects.remove(o)
def report(b):
    print(f"   factor {b.factor} loose {b.loose} notes {b.notes} carried {b.carried:.0f} stood {b.stood:.0f} {L.now['took']*1000:.0f} ms nodes {len(b.frame.nodes)}")
    for p in b.solid: print(f"   {p.name:16s}{p.word:7s}{p.use*100:7.1f}% sag {p.sag*1000:.2f}mm {p.weight:.0f}kg  {L.verdict(p,b)[0]}")
bpy.ops.flow_sim.load_example(kind='FRAME'); b=L.work(S); ok('frame',b and b.ok,L.now['fault']); report(b)
ok('all held',not b.loose and not b.notes); ok('balance',abs(b.carried+b.stood)<1e-3*b.stood)
want=sum(p.weight for p in b.solid)*9.80665+1500*9.80665+50*47.88*(b.solid[-1].size[0]*b.solid[-1].size[1]); ok('weights add up',abs(b.stood/want-1)<2e-3,b.stood,want)
sp,co=L.skin(b,S); ok('skin',len(sp)==len(co)>1000,len(sp)); e,t=L.arrows(b,S); ok('arrows',len(e)>0)
for o in list(S.objects): bpy.data.objects.remove(o)
bpy.ops.flow_sim.load_example(kind='STAND'); b=L.work(S); ok('stand',b and b.ok,L.now['fault']); report(b)
tank=S.objects['Fish Tank']; print('   ',L.now['loads'])
kg=dict(L.now['loads'][0])['Fish Tank']; ok('tank weighs',300<kg<800,kg)
use=b.use; tank.flow_part.fill=20; b=L.work(S); ok('emptier is lighter',b.use<use,b.use,use)
f=S.objects['Stand Beam'].flow_load; f.area_psf=40; ok('units',abs(f.area_kpa-1.915)<.01,f.area_kpa); f.area=0
f.floor='HOME'; ok('floor preset',abs(f.area_psf-40)<1e-3); f.floor='NONE'
S.objects['Stand Post'].location.x+=3; b=L.work(S); ok('moved post stands alone',b.ok); report(b)
S.flow_loads.place="CURSOR"
for k in (*(q for q in L.PROFILES if ':' not in q),*L.FLATS,'WEIGHT','PUSH'): bpy.ops.flow_sim.load_add(kind=k)
b=L.work(S); ok('all kinds',b.ok,L.now['fault']); report(b)
u,s=b.use,b.frame.u.copy(); L.now['key']=None; L.now['touched']=True; n=0; most=0; t0=time.time()
while (L.now['touched'] or L.now['job']) and time.time()-t0<100:
    a=time.perf_counter(); L.tick(); most=max(most,time.perf_counter()-a); n+=1; time.sleep(.001)
ok('the same in short steps',n>10 and L.now['building'] is not b and abs(L.now['building'].use/u-1)<1e-6 and abs(L.now['building'].frame.u-s).max()<1e-6*abs(s).max(),n,'%.1f s'%(time.time()-t0),len(s),'nodes'); ok('no long pause',most<1.5,round(most,3))
f=M.statics.Frame(); q=[f.node((x,0,0)) for x in range(30)]; [f.beam(x,x+1,2e11,8e10,M.statics.Section(1e-3,1e-6,1e-6,1e-6)) for x in range(29)]; f.factor(); ok('a loose chain is found whole',len(f.loose)==6 and all(any(abs(w.reshape(-1,6)[k]).max()>.1*abs(w).max() for _l,w in f.loose) for k in q),len(f.loose))
for o in list(S.objects): bpy.data.objects.remove(o)
r=M.api.structure(); ok('empty scene',r['found'] is False,r)
bpy.ops.flow_sim.load_example(kind='FRAME'); r=M.api.structure(); ok('api',r['found'] and 0<r['use']<1 and len(r['pieces'])==9,r['pieces']['Main Beam'])
bpy.ops.flow_sim.load_add(kind='PUSH'); a=C.object; a.location=(0,-6*.3048,3.4); a.flow_load.force=200000; q=M.api.structure(); ok('a push down adds',q['load_n']-r['load_n']>199999,q['load_n'],r['load_n']); ok('and works it hard',q['use']>r['use'])
bpy.ops.wm.save_as_mainfile(filepath='/tmp/t/lo.blend'); bpy.ops.wm.open_mainfile(filepath='/tmp/t/lo.blend'); w=M.api.structure(); ok('the same after loading',w==q)
C=bpy.context; S=C.scene; S.unit_settings.scale_length=0.01
for o in S.objects:
    o.scale*=100; o.location*=100
C.view_layer.update(); w=M.api.structure(); ok('the same in centimeters',abs(w['use']/q['use']-1)<2e-3,w['use'],q['use'])
bpy.ops.preferences.addon_disable(module='bl_ext.user_default.flow_sim'); ok('turns off',not hasattr(bpy.types.Object,'flow_load'))
print('BAD',bad)
