"""The classic diagram: every part has its own place, wires are square, go from terminal to terminal, and the parts in 3D stay."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib,numpy as np,time
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; C,D,N,M=[importlib.import_module(P+n) for n in 'schematic diagram nodes model'.split()]; S=bpy.context.scene; X=bpy.context; net=S.flow_net
def look(kind):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    net.live=False; bpy.ops.flow_sim.example(kind=kind); X.view_layer.update(); N.ensure(S); N.pull(S,True)
    t=time.perf_counter(); r=D.refresh(S); ms=1000*(time.perf_counter()-t)
    solid=[o for o in C.parts(S) if not C.is_tube(o)]; tubes=[o for o in C.parts(S) if C.is_tube(o)]; sp=r['spots']
    print(kind,round(ms),'ms',{k:tuple(int(x) for x in v) for k,v in sp.items()}); print('  ',{k:[tuple(int(round(x)) for x in p[:2]) for p in v] for k,v in r['ways'].items()},'stubs',len(r['stubs']))
    ck('all placed',set(sp)=={o.name for o in solid}); ck('all wired',set(r['ways'])=={o.name for o in tubes})
    q=[(a,b) for a in sp for b in sp if a<b and abs(sp[a][0]-sp[b][0])<4 and abs(sp[a][1]-sp[b][1])<4]; ck('nothing on top of another',not q,q)
    ck('square',all(min(abs(d[:2]))<1e-6 for w in r['ways'].values() for d in np.diff(w,axis=0)))
    miss=[(o.name,k) for o in tubes for k,h in enumerate(C.hosts(o)) if h and h.name in sp and min(np.linalg.norm(p-r['ways'][o.name][-k]) for _s,p,_w in D.terminals(h))>1e-6]; ck('ends at terminals',not miss,miss)
    ck('no wire through a part',not [ (n,p) for n,w in r['ways'].items() for p,(x,y,_q) in sp.items() for a,b in zip(w,w[1:]) for u in np.linspace(0,1,41) if abs((a+(b-a)*u)[0]-x)<1.4 and abs((a+(b-a)*u)[1]-y)<1.4])
    return sp
E=importlib.import_module(P+'examples')
for kind in E.BUILD: look(kind)

# changes: the diagram has its own places, a wire drawn there is a real one
look('ELECTRICITY'); ob=S.objects; g,l,w=ob['Generator'],ob['Lamp'],ob['Heater']; at={o.name:o.location.copy() for o in C.parts(S)}
D.pin(S); D.put(l,16,-11,0); r=D.refresh(S); ck('moved in the diagram only',r['spots']['Lamp'][:2]==(16,-11) and r['spots']['Switch'][:2]==(24,0) and all((ob[n].location-v).length<1e-6 for n,v in at.items()))
D.put(l,16,-11,1); D.refresh(S); ck('turned',abs(D.terminals(l)[0][2][0])==1,D.terminals(l)[0][2])
m=C.add(X,'MOTOR',D.room_for(S,'MOTOR'),'TOP'); ck('free place in 3D',not [p for p in C.touches(S) if m in p]); D.put(m,40,-3,0); c=D.cable(X,'CABLE',(m,'AUTO'),(ob['Switch'],'OUT')); N.pull(S,True); r=D.refresh(S); ck('a real cable',set(C.hosts(c))=={m,ob['Switch']} and N.find_link(c,m)[0] is not None and c.name in r['ways'],C.hosts(c))
b=C.add(X,'BUZZER',D.room_for(S,'BUZZER'),'TOP'); c2=D.cable(X,'CABLE',(b,'AUTO'),(c,'AUTO')); N.pull(S,True); r=D.refresh(S); ck('a branch of a cable',set(C.hosts(c2))=={b,c} and len(r['dots'])>0,C.hosts(c2),r['dots']); ck('new part beside the others',b.name in r['spots'])
to=(ob['Heater'],'AUTO'); C.replug(X,c2,C.hosts(c2).index(c),D.led(S,c2,C.hosts(c2).index(c),(*to,None,None)),to); N.pull(S,True); D.refresh(S); ck('plugged elsewhere',set(C.hosts(c2))=={b,ob['Heater']},C.hosts(c2)); k=C.hosts(c2).index(b); C.replug(X,c2,k,D.led(S,c2,k,(None,'AUTO',None,None)),None); N.pull(S,True); r=D.refresh(S); ck('taken off',C.hosts(c2)[k] is None and not [p for p in C.touches(S) if p=={b,c2}] and c2.name in r['ways'],C.hosts(c2))
q=[o for o in C.parts(S) if C.is_tube(o) and C.hosts(o)==[ob['Switch'],l]][0]; C.delete(X,[l]); N.pull(S,True); r=D.refresh(S); ck('a loose cable shows',np.linalg.norm(np.diff(r['ways'][q.name],axis=0)).round(2)>=3,r['ways'][q.name][:,:2].tolist()); l=C.add(X,'LOAD',D.room_for(S,'LOAD'),'TOP'); l.name='Lamp'; D.put(l,16,-11,0); N.pull(S,True)
d=l.copy(); d.data=l.data.copy(); X.collection.objects.link(d); d.location.x+=3; X.view_layer.update(); N.pull(S,True); r=D.refresh(S); ck('a copy gets its own place',r['spots'][d.name][:2]!=r['spots']['Lamp'][:2]); D.tidy(S); r=D.refresh(S); ck('arranged again',not l.flow_part.sheet_set and r['spots']['Lamp']!=(16,-11,0),r['spots']['Lamp'])
S.frame_set(5); t=time.perf_counter(); [D.refresh(S) for _ in range(20)]; print('look again',round(50*(time.perf_counter()-t),2),'ms')
print('BAD',bad)
