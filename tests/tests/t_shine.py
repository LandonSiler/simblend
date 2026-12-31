"""LEDs and lamps give real light that follows the simulation."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import math
SH=M.shine; L=M.live; MO=M.modules; A2=bpy.types.WindowManager.flow_api
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
def near(a,b,k=.02): return abs(a-b)<=k*abs(b)
ck('LED sheets',near(SH.PER_AMP['RED']*.02,1.98) and near(SH.PER_AMP['WHITE']*.02,3.7) and near(SH.PER_AMP['BLUE']*.02,1.44),{k:round(v*.02,2) for k,v in SH.PER_AMP.items()})
ck('lamps',near(SH.rated(100),1750) and near(SH.rated(60),880) and near(SH.rated(.945),6.53) and 8<SH.rated(1.2)<9.5,SH.rated(1.2))
hot=[SH._hot(t) for t in (1200,2000,2750,3500)]; ck('redder when cooler',all(a[1]<b[1] and a[2]<=b[2] for a,b in zip(hot,hot[1:])) and all(h[0]==1 for h in hot),hot)
def wipe():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
def lights(): return [o for o in S.objects if o.get('flow_kind')=='LIGHT']
def skins(): return [o for o in S.objects if o.get('flow_kind')=='GLOW']
def go(f=12):
    L.set_live(S.flow_net,True); S.frame_set(1); L.refresh(S); L._run.compute(f+2-L._run.ready()); S.frame_set(f); SH.show(S)
wipe(); M.bench_plans.build(S,'DIMMER')
for o in S.objects:
    m=M.brain.maker_of(o) if o.type=='MESH' and o.flow_bench.kind=='CONTROLLER' else None
    if m: m.prepare(o)
pot=next(o for o in S.objects if o.flow_bench.kind=='POT'); led=next(o for o in S.objects if o.flow_bench.kind=='LED'); got=[]
for x in (0,30,60,100):
    pot.flow_part.position=x; L.drop(); go(); got.append((lights()[0].data.energy,skins()[0].color[3]))
ck('one light and one skin',len(lights())==1==len(skins()) and lights()[0].parent==led,[o.name for o in S.objects]); ck('brighter with the knob',all(a[0]<b[0] and a[1]<b[1] for a,b in zip(got,got[1:])) and got[0][0]<1e-4,got)
row=M.display.row_of(S.flow_net.electric_field,led.name,12); tone=SH.color(led,row); lm=SH.lumens(led,row); real=lm/179/sum(a*b for a,b in zip(tone,SH.WEIGHT))
ck('as much as it should',near(lights()[0].data.energy,real*(SH.BENCH*led.matrix_world.median_scale)**2,.001),lm); ck('label',any(' lm' in t for t in M.display.lines_for(S.flow_net.electric_field,led.name,12)),M.display.lines_for(S.flow_net.electric_field,led.name,12))
n=S.flow_net; n.light_size='TRUE'; ck('true size',near(lights()[0].data.energy,real,.001)); n.light_gain=3; ck('gain',near(lights()[0].data.energy,3*real,.001)); n.light_gain=1; n.light_size='MODEL'
low=lights()[0].location.z; n.light_shadows=True; ck('shadows',lights()[0].data.use_shadow and lights()[0].location.z>low and len(lights())==1); n.light_shadows=False
C.view_layer.update(); L.refresh(S); L._state['touched']=False; seen=[]; ours=L._ours; L._ours=lambda t:(ours(t) and (seen.append((t.name,type(t).__name__)) or True)); lights()[0].data.energy*=2; skins()[0].color[3]=.1; C.view_layer.update(); L._ours=ours; print(seen); ck('no new reading',not L._state['touched']); 
led.flow_part.led_color='BLUE'; L.refresh(S); go(); SH.sync(S); SH.show(S); ck('blue',len(lights())==1 and lights()[0].data.color[2]>.9,tuple(lights()[0].data.color))
n.real_lights=False; ck('off',not lights() and not skins()); n.real_lights=True; ck('on',len(lights())==1)
bpy.data.objects.remove(led); SH.sync(S); ck('gone with its part',not lights() and not skins() and not [x for x in bpy.data.lights if x.get('flow_kind')])
# a result from Calculate, and lamps of the network
wipe(); L.drop(); key=[r[0] for r in MO.listed() if 'motion' in r[0]][0]; MO.add(key,S); lamps=[o for o in S.objects if o.type=='MESH' and SH.is_lamp(o)]; print(key,[o.name for o in lamps])
S.frame_end=30; n.frames=30 if hasattr(n,'frames') else 0
try: bpy.ops.flow_sim.run()
except Exception as e: print(e,[x for x in dir(bpy.ops.flow_sim) if 'calc' in x or 'sim' in x or 'bake' in x])
ck('calculated',L.stored(n)); ck('lamps have lights',len(lights())==len(lamps)>0,len(lights()),len(lamps)); e=[]
for f in (1,15,29): S.frame_set(f); e.append([o.data.energy for o in lights()])
print(e); ck('panels ignore them',not [o for o in M.sun._lamps(S) if o.get('flow_kind')])
load=lamps[0]; load.flow_part.shines='OFF'; ck('told not to',len(lights())==len(lamps)-1); load.flow_part.shines='AUTO'
import tempfile,os; p=tempfile.mktemp('.blend'); want=[round(o.data.energy,6) for o in lights()]; bpy.ops.wm.save_as_mainfile(filepath=p); bpy.ops.wm.open_mainfile(filepath=p); S=bpy.context.scene; SH.sync(S); ck('saved',len(lights())==len(lamps)); os.remove(p)
print('BAD',bad)
