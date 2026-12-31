"""Ways of cables and pipes: shaping them keeps their ends, thickness, links and settings, and the lengths are exact."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib,numpy as np
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; R,A,G,E,M=[importlib.import_module(P+n) for n in 'routes anchor geometry examples model'.split()]; S=bpy.context.scene; ax=(0,1)
ax=list(ax); up=bpy.context.view_layer.update; V=lambda *p:np.array(p,float); L=lambda p:float(R.lengths(np.asarray(p))[-1])
# pure
a,b=V(0,0,1),V(2,1,2); q=R.square(a,b,ax,.1); ck('square ends',np.allclose(q[0],a) and np.allclose(q[-1],b) and len(q)==4); ck('square lies on the grid',all(min(abs(d[:2]))<1e-9 for d in np.diff(q,axis=0)),q.tolist())
p=R.push(np.array((a,V(2,0,1))),(1,0),(0,.3),.5,ax); ck('push moves the middle, not the ends',abs(p[:,1].max()-.3)<.02 and p[0][1]==p[-1][1]==0,round(p[:,1].max(),3)); n=R.neat(p,.5); ck('few points',4<len(n)<30,len(n)); t=p
for _ in range(60): t=R.smooth(t,(1,0),.8,ax)
ck('smooth takes it back',t[:,1].max()<.75*p[:,1].max(),round(t[:,1].max(),3))
s=R.squared(n,ax,.1); ck('onto the grid',all(min(abs(d[:2]))<1e-9 for d in np.diff(s,axis=0)[1:-1]) and np.allclose(s[-1],n[-1]),len(s))
c=R.carry_end(q,1,V(2.5,1.5,2),ax,.1); ck('end carried on the grid',np.allclose(c[-1],(2.5,1.5,2)) and np.allclose(c[0],a) and all(min(abs(d[:2]))<1e-9 for d in np.diff(c,axis=0)),c.round(2).tolist())
z=R.shift_stretch(q,1,(.33,.0,),ax,.1); ck('stretch moved',np.allclose(z[0],a) and np.allclose(z[-1],b) and abs(z[1][0]-1.3)<.06,z.round(2).tolist())
z=R.shift_stretch(np.array((a,V(2,0,1))),0,(0,.4),ax,.1); ck('a straight wire gets a bay',len(z)==4 and abs(z[1][1]-.4)<1e-9,z.round(2).tolist())
# in the scene
E.electricity(bpy.context); up(); A.capture(S); w=S.objects['Lamp Cable']; r=R.of(w); print(r.round(3).tolist()); ck('knows its points',len(r)==3); wide=R.radius(w); ck('radius',abs(wide-.05)<1e-3,wide)
f=w.flow_part; ties=[t.part for t in(f.tie_a,f.tie_b)]; print([t and t.name for t in ties]); d,joins=f.diameter,len(M.touching(S)); r2=np.insert(r,2,V(4.8,2,.4),0); r2[2][1]=2.6
ck('built',R.build(w,r2)); up(); ck('same thickness',abs(R.radius(w)-wide)<1e-3,R.radius(w)); ck('points come back',np.abs(R.of(w)-r2).max()<1e-5); ck('ties kept',[t.part for t in(f.tie_a,f.tie_b)]==ties and f.diameter==d); ck('joints kept',len(M.touching(S))==joins,joins,len(M.touching(S)))
g=G.tube(G.shape_of(w,bpy.context.evaluated_depsgraph_get()))[0]; exact=L(R.rounded(r2,wide)); ck('exact length',abs(L(g)-exact)<1e-5*exact,L(g),exact)
A.capture(S); lamp=S.objects['Lamp']; lamp.location.x+=.5; up(); e=R.of(w); ck('follows the lamp',abs(e[-1][0]-r2[-1][0]-.5)<1e-3,e[-1]); A.capture(S); ck('points still fit',np.abs(R.of(w)-e).max()<1e-4 and len(R.of(w))==len(r2),len(R.of(w)))
w.scale=(1,1,1); w.location+=__import__('mathutils').Vector((.2,0,0)); w.rotation_euler.z=.4; up(); e=R.of(w); R.build(w,e); up(); ck('turned object',np.abs(R.of(w)-e).max()<1e-5)
# one curve
c=R.curve(np.array([(0,0,0),(1,0,0),(1,1,0),(3,1,0.)])); ck('curve goes through its points',all(min(np.linalg.norm(c-p,axis=1))<1e-9 for p in((1,0,0),(1,1,0),(3,1,0))) and 4<L(c)<4.6,round(L(c),3)); q=R.push(np.array([(0,0,0),(4,0,0.)]),(2,0),(0,1),1.,ax); n2=R.neat(q,1.); c=R.curve(n2); ck('straight parts stay straight',np.abs(c[c[:,0]<.8][:,1]).max()<.02 and abs(c[:,1].max()-1)<.03,len(n2))
R.build(w,n2+R.of(w)[0],None,True); up(); ck('soft is kept',R.is_soft(w)); g=G.tube(G.shape_of(w,bpy.context.evaluated_depsgraph_get()))[0]; ck('exact length of a curve',abs(L(g)-L(c))<1e-4,L(g),L(c)); R.build(w,R.of(w)); ck('still soft',R.is_soft(w)); R.build(w,R.of(w),None,False); ck('no longer',not R.is_soft(w))
# a tube made by hand
m=bpy.data.meshes.new('h'); v,fa,_,_=E.sweep(np.array([(0,0,0),(1,0,0),(1.5,.5,0),(3,.5,0.)]),.05,'CABLE'); m.from_pydata(v,[],fa); h=E.add(bpy.context,'Hand',m,'CABLE',{}); h.location=(0,5,0); up(); e=R.of(h); ck('measured',np.allclose(e[0],(0,5,0),atol=1e-3) and np.allclose(e[-1],(3,5.5,0),atol=1e-3) and len(e)<8,e.round(2).tolist()); ck('radius by hand',abs(R.radius(h)-.05)<1e-4,R.radius(h))
print('BAD',bad)
