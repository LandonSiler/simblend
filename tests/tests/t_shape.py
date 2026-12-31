"""Resizing a part waits with the calculation until it is done, and the end result is the same as from the start."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib,time
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; L=importlib.import_module(P+'live'); MO=importlib.import_module(P+'modules'); S=bpy.context.scene
MO.add(next(k for k,m in MO.listed() if 'olar' in m['name']),S); S.flow_net.live=True; L._state['lazy']=True
def run(n=400):
    for _ in range(n):
        w=L.tick()
        if L._run and L._run.sim and not L._run.next and not L.shaping() and w>=.05: return
        time.sleep(.002)
L._state['shaped']=-1e9; run(); b=next(o for o in S.objects if o.type=='MESH' and o.flow_part.role=='BATTERY'); r=L._run; first=r.sim; a=b.flow_part.measured; print(a)
spent=0
for k in range(12):
    b.scale=(1+k*.1,)*3; bpy.context.view_layer.update(); t=time.perf_counter(); L.tick(); spent=max(spent,time.perf_counter()-t)
    ck('waits',L._run.sim is first and L.shaping()) if k in(0,11) else None
ck('costs little',spent<.03,round(1000*spent,1)); ck('old numbers stay',b.flow_part.measured==a)
time.sleep(L.SHAPED+.05); run(); ck('new simulation',L._run.sim is not first,L.shaping()); m=b.flow_part.measured; print(m); ck('new size counts',m!=a)
L.drop(); run(); ck('same as from the start',b.flow_part.measured==m,b.flow_part.measured)
# a change that comes while the last one is still being taken over
b.scale=(2,2,2); bpy.context.view_layer.update(); time.sleep(L.SHAPED+.05); L.tick(); b.scale=(1,1,1); bpy.context.view_layer.update(); L.tick(); ck('dropped halfway',L._run.next is None)
time.sleep(L.SHAPED+.05); run(); ck('back again',b.flow_part.measured==a,b.flow_part.measured)
print('BAD',bad)
