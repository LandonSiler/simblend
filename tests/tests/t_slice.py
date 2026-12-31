src=open('/tmp/t/t_pace.py').read().split("if can:\n    load(3)")[0]
exec(src)
import pickle
def same(a,b):
    if isinstance(a,np.ndarray) or isinstance(b,np.ndarray): return np.array_equal(np.asarray(a),np.asarray(b),equal_nan=True) if np.asarray(a).dtype.kind in 'fiub' else True
    if isinstance(a,dict): return a.keys()==b.keys() and all(same(a[k],b[k]) for k in a)
    if isinstance(a,(list,tuple)): return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
    if isinstance(a,float) and a!=a: return b!=b
    return a==b if isinstance(a,(int,float,str,bool,type(None))) else True
def rows(run): return {d:{k:[np.array(x) for x in v[:12]] for k,v in rec.items()} for d,rec in run.records.items()}
def far(a,b):
    w=0
    for d in a:
        for k in a[d]:
            for x,y in zip(a[d][k],b[d][k]):
                x,y=np.asarray(x),np.asarray(y)
                if x.dtype.kind=='f' and x.size and not np.array_equal(x,y,equal_nan=True): e=np.nanmax(abs(x-y)/np.maximum(np.nanmax(abs(x)),1e-30)); w=max(w,e); print('    ',d,k,e) if e>1e-9 else 0
    return w
for keys,leave in (((3,6,8),0),((4,17,19),0),((21,24,26),0),((4,17,19),1),((3,6,8),1)):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    live.drop()
    for n,i in enumerate(keys): mods.add(READY[i],C.scene,(9*n,0,0))
    for o in bpy.data.objects:
        m=M.brain.maker_of(o) if o.type=='MESH' and o.flow_bench.kind=='CONTROLLER' else None
        if m: m.prepare(o)
    C.view_layer.update(); live.refresh(C.scene); run=live._run; run.compute(12-run.ready()); whole=rows(run); st=run.states[:12]; notes=run.warnings()
    live.drop(); live.refresh(C.scene); run=live._run; run.compute(1); turns=0
    while run.ready()<12:
        run.compute(12-run.ready(),1e-9); turns+=1; run.warnings(); run.board('x',5)
        if leave and turns%50==7: run.leave(); ck('left',run.half is None)
    now=rows(run); ck('same numbers',far(whole,now)<1e-4 if leave else same(whole,now),(keys,turns,far(whole,now))); ck('pauses',turns>12,turns); ck('same notes',run.warnings()==notes)
print('BAD',bad)
