exec(open('/tmp/t/t_api.py').read().split("\n")[0])
import json,importlib
A=bpy.types.WindowManager.flow_api; L=importlib.import_module('bl_ext.user_default.flow_sim.modules'); bad=0
def ck(n,x,m=''):
    global bad
    if not x: bad+=1; print('FAIL',n,m)
def wipe():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
rows=[r for r in A.modules() if not r['own']]; print(len(rows)); ck('19',sum(not r['own'] for r in rows)==19)
G=M.guide
for k,m in L.listed():
    if k.startswith('OWN'): L.delete(k); continue
    ck('page '+k,all(p in G.guide_text.PAGES for _a,_b,p in L.contents(m)),L.contents(m)); ck('shape '+k,L.shape(k) is not None)
    names={r.get('name') for r in [*m['circuit'].get('parts',()),*m['circuit'].get('breadboard',())]}
    for n,e,t in m['ports']:
        if '.' in e: ck('port '+k,e.split('.')[0] in names,e)
wipe(); n=0; import time; import cProfile,pstats; pr=cProfile.Profile()
for r in rows:
    t=time.time(); pr.enable(); before=len(bpy.data.objects); made=A.add_module(r['name'],undo=False); C.view_layer.update(); n+=len(made); pr.disable(); print(r['name'],round(time.time()-t,2),len(bpy.data.objects),flush=True); ck('names',all(bpy.data.objects.get(a) is b for a,b in made.items()))
pstats.Stats(pr).sort_stats('cumtime').print_stats(28)
t=time.time(); s=A.read(); print('read',time.time()-t,flush=True); pr=cProfile.Profile(); sim=M.model.Simulation(C); sim.begin(); t=time.time(); pr.enable(); sim.step(0); print('step',time.time()-t,net.time_scale,flush=True); pr.disable(); pstats.Stats(pr).sort_stats('tottime').print_stats(22); sys.stdout.flush(); r=A.simulate(1); f=r['findings']; print(n,len(f)); [print(x) for x in f[:12]]; ck('sound',not f)
try: A.add_module('blinking lihgt'); ck('x',0)
except A.SpecError as e: print(e.problems)
print([m['name'] for m in A.modules('motor')]); k=A.save_module('Two',names=['LED','Resistor'],line='l'); print(k,A.modules('Two')); L.delete(k)
print(G.split(1900,'FlowBenchTree')[1],[r[0] for r in G.split(800,'FlowModuleTree')[0]],[r[0] for r in G.split(800,'FlowModuleTree')[1]])
print('BAD',bad)
