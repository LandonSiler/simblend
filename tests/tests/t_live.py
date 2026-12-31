import sys,bpy,importlib,time,numpy as np
bpy.ops.extensions.package_install_files(filepath='/tmp/t/simblend-0.43.0.zip',repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); L=M.live; C=bpy.context; S=C.scene; n=S.flow_net; bad=0
def ok(name,c,*x):
    global bad; bad+=not c; print('ok ' if c else 'BAD',name,*x,flush=True)
def build(ex):
    M.clear(C)
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    S.frame_set(1); M.live.set_live(n,False)
    n.frames=200; r=M.examples.BUILD[ex](C); C.view_layer.update(); S.frame_end=200; return r
def spin(k=4000):
    for i in range(k):
        r=L.tick(); C.view_layer.update()
        if r and r>=.05: return i
    print('never idle'); return k
SC=['PRECISE','BALANCED','FAST']
for ex in ('ELECTRICITY','SOLAR POWER','AC BACKUP','WATER','CHEMICALS'):
    build(ex); M.run(C); keep={}
    for k in('electric','fluid'):
        f=getattr(n,k+'_field')
        if f: keep[k]=[None if x is None else x.copy() for x in M.display.table_of(f)]
    M.clear(C); L.set_live(n,True); n.live_accuracy='BALANCED'
    t=time.perf_counter(); L.refresh(S); t0=time.perf_counter()-t; run=L._run
    t=time.perf_counter(); run.compute(199); t1=time.perf_counter()-t
    for k,want in keep.items():
        f=getattr(n,k+'_field'); got=M.display.table_of(f)
        for a,b in zip(want,got):
            if a is None: ok('none',b is None); continue
            e=np.abs(a-b).max((0,1))/np.maximum(np.abs(a).max((0,1)),1e-9); ok(f'{ex} {k} same as Calculate',a.shape==b.shape and e.max()<2e-3,'%.1e'%e.max())
    t=time.perf_counter()
    for f in range(1,101): S.frame_set(f)
    t2=(time.perf_counter()-t)/100
    L.set_live(n,False); C.view_layer.update(); L.set_live(n,True); 
    t=time.perf_counter(); 
    for i in range(20): L.Setup(S)
    t3=(time.perf_counter()-t)/20
    t=time.perf_counter(); L._state['moved']=True; run.stale=True; L.refresh(S); t4=time.perf_counter()-t
    ok(ex+' times',True,'start %.2f s, step %.1f ms, playback incl. drawing nodes %.1f ms, settings check %.2f ms, change %.0f ms'%(t0,t1/199*1e3,t2*1e3,t3*1e3,t4*1e3))
print('BAD',bad)
