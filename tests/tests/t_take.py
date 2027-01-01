src=open('/tmp/t/t_slice.py').read().split("def far(a,b)")[0]
exec(src)
load(8); r=next(o for o in C.scene.objects if o.flow_part.role=='RESISTOR')
def edit(k): r.flow_part.resistance=200+k
for spot in (1,6):
    C.scene.frame_set(spot)
    edit(0); live.refresh(C.scene); a=live._run; a.compute(6); 
    edit(50); live.refresh(C.scene); a=live._run; a.compute(5); whole={d:{k:[np.array(x) for x in v] for k,v in rec.items()} for d,rec in a.records.items()}; n=a.ready()
    edit(0); live.refresh(C.scene); live._run.compute(6); edit(50); worst=0; t0=live._run.sim.serial; turns=0
    while True:
        t=time.perf_counter(); done=live.refresh(C.scene,seconds=.004); worst=max(worst,time.perf_counter()-t); turns+=1
        if done: break
        ck('old one stays',live._run.sim.serial==t0) if turns==3 else 0
        live._run.show(C.scene,2)
    b=live._run; b.compute(5); now={d:{k:[np.array(x) for x in v] for k,v in rec.items()} for d,rec in b.records.items()}
    ck('taken over in parts',turns>2 and b.next is None,(turns,round(worst*1000)))
    print(n,b.ready(),b.base)
    ck('same shape',whole.keys()==now.keys() and all(whole[d].keys()==now[d].keys() for d in whole))
    worst=0
    for d in whole:
        for k in whole[d]:
            x,y=whole[d][k],now[d].get(k,[])
            if len(x)!=len(y) or any(p.shape!=q.shape for p,q in zip(x,y)): ck('shape %s %s'%(d,k),False,(len(x),len(y))); continue
            for p,q in zip(x,y):
                if p.size and p.dtype.kind in 'fiub':
                    p,q=p.astype(float),q.astype(float); e=float(np.nanmax(np.abs(p-q)/(np.abs(p)+1e-9))) if not np.array_equal(p,q,equal_nan=True) else 0
                    if e>worst: worst=e; where=(d,k)
    ck('same numbers',worst<1e-9,worst); worst and print(where)
print('BAD',bad)
