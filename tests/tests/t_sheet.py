"""The Schematic: parts and wires drawn there are the ones in 3D, wires follow, crossing ones do not connect, and it all simulates."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib,numpy as np,time
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; C,R,A,G,E,M,N,L=[importlib.import_module(P+n) for n in 'schematic routes anchor geometry examples model nodes live'.split()]; S=bpy.context.scene; X=bpy.context; net=S.flow_net
ortho=lambda p,ax=(0,1):all(min(abs(d[list(ax)]))<1e-6 for d in np.diff(p,axis=0))
def linked(a,b): return N.find_link(a,b)[0] is not None
def cut(a,b): return any(c.target==y for x,y in((a,b),(b,a)) for c in x.flow_part.cuts)
def join(kind,a,sa,b,sb,grid=.1):
    r=C.thick(S,kind,[a,b]); return C.wire(X,kind,C.lay('TOP',C.spots(a,sa,'TOP',r),C.spots(b,sb,'TOP',r),grid,[C.box(o,'TOP') for o in C.parts(S) if not C.is_tube(o) and o not in(a,b)]),(a,sa),(b,sb))
g=C.add(X,'GENERATOR',(0,0),'TOP'); r=C.add(X,'RESISTOR',(2,1),'TOP'); l=C.add(X,'LED',(4,-1),'TOP'); ck('port where asked',np.allclose(np.array(C.shape(r,'TOP').port)[:2]+np.array(r.location)[:2],(2,1),atol=1e-5)); ck('stands on the floor',abs(min((r.matrix_world@__import__('mathutils').Vector(c)).z for c in r.bound_box))<1e-5)
ck('sides',[t[0] for t in C.terminals(r,'TOP')]==['IN','OUT'] and len(C.terminals(g,'TOP'))==4,[(t[0],t[1].round(2).tolist()) for t in C.terminals(r,'TOP')])
w1=join('CABLE',g,'AUTO',r,'IN'); w2=join('CABLE',r,'OUT',l,'IN'); ck('drawn on the grid',ortho(R.of(w1)) and ortho(R.of(w2)),R.of(w1).round(2).tolist(),R.of(w2).round(2).tolist()); ck('linked',linked(g,w1) and linked(w1,r) and linked(r,w2) and linked(w2,l)); ck('tied',C.hosts(w1)==[g,r] and C.hosts(w2)==[r,l],C.hosts(w1),C.hosts(w2))
g.flow_part.volts=9; r.flow_part.resistance=350;
net.live=False; net.frame_start=1; net.frame_end=10; bpy.ops.flow_sim.run()
D=importlib.import_module(P+'display'); f=net.electric_field; row=lambda o:D.row_of(f,o.name,S.frame_current) if f else None; print({o.name:round(row(o)['flow'],5) for o in(g,w1,r,w2,l)}); ck('current flows',row(l)['flow']>.01); ck('way of the current',row(w1)['state']==1==row(w2)['state'],row(w1)['state'],row(w2)['state'])
# moving
s=C.Shift(X,[r],'TOP'); old=R.of(w1),R.of(w2)
for k in range(1,6): s.move(X,(0,.1*k,0),.1)
s.end(X); ck('moved in 3D',abs(r.location.y-1.5)<1e-4,r.location.y); ck('wires follow',np.allclose(R.of(w1)[-1],old[0][-1]+(0,.5,0),atol=1e-4) and np.allclose(R.of(w2)[0],old[1][0]+(0,.5,0),atol=1e-4) and np.allclose(R.of(w1)[0],old[0][0],atol=1e-4)); ck('still on the grid',ortho(R.of(w1)) and ortho(R.of(w2)),R.of(w1).round(2).tolist()); ck('still tied',C.hosts(w1)==[g,r] and C.hosts(w2)==[r,l]); ck('thickness',abs(R.radius(w1)-s.tubes[w1][1])<1e-5)
s=C.Shift(X,[r],'TOP'); s.move(X,(.3,.7,0),.1); s.undo(X); ck('Esc puts it back',abs(r.location.y-1.5)<1e-4 and np.allclose(R.of(w1),s.tubes[w1][0],atol=1e-4))
s=C.Shift(X,[g,r,l],'TOP'); a=R.of(w1); s.move(X,(1,1,0),.1); s.end(X); ck('all together keep their shape',np.allclose(R.of(w1),a+(1,1,0),atol=1e-4))
s=C.Shift(X,[r],'TOP'); s.turn(X,1,.1); s.end(X); t=C.terminals(r,'TOP'); ck('turned',abs(t[0][2][1])>.99 and np.linalg.norm(R.of(w1)[-1]-t[0][1])<.05,t[0][1].round(3),R.of(w1)[-1].round(3)); s=C.Shift(X,[r],'TOP'); s.turn(X,3,.1); s.end(X)
# a wire that crosses others does not connect
q=C.add(X,'BATTERY',(3,4),'TOP'); m=C.add(X,'MOTOR',(3,-3),'TOP'); w3=join('CABLE',q,'AUTO',m,'AUTO',0.0); X.view_layer.update(); a=R.of(w3); pairs=C.touches(S); hit=[p for p in pairs if w3 in p and not p&{q,m}]; print('crosses',[sorted(o.name for o in p) for p in hit])
z=float(R.of(w2)[0][2]); C.routes.build(w3,np.array([a[0],(a[0][0],a[0][1]-1,z),(a[0][0]-.0,-1.5,z),a[-1]])); C.settle(X,{w3},pairs); now=C.touches(S); hit=[p for p in now if w3 in p and not p&{q,m}]; ck('it really crosses in 3D',len(hit)>0,[sorted(o.name for o in p) for p in hit]); ck('but does not connect',all(cut(*p) for p in hit)); bpy.ops.flow_sim.run(); f=net.electric_field; ck('LED current unchanged',.01<row(l)['flow']<.03,row(l)['flow'])
s=C.Shift(X,[q,m],'TOP'); s.move(X,(4,0,0),.1); s.end(X); ck('apart again: the mark is gone',not any(c.passing for o in C.parts(S) for c in o.flow_part.cuts))
# a branch
mid=C.route(w2)[1]; k=len(mid)//2; spot=(mid[k]+mid[k-1])/2; b=C.add(X,'BUZZER',(6,3),'TOP'); rr=C.thick(S,'CABLE',[w2,b]); w4=C.wire(X,'CABLE',C.lay('TOP',[(spot,None)],C.spots(b,'AUTO','TOP',rr),.1),(w2,'AUTO'),(b,'AUTO')); ck('branch',linked(w2,w4) and C.hosts(w4)==[w2,b],C.hosts(w4)); s=C.Shift(X,[l],'TOP'); s.move(X,(0,-1,0),.1); s.end(X); e=R.of(w4)[0]; ln=C.route(w2)[1]; gap=min(np.linalg.norm(p-e) for p in R.dense(ln,.01)); ck('branch stays on its wire',gap<.02 and C.hosts(w4)[0]==w2,round(gap,4),C.hosts(w4))
# plug elsewhere, take off, delete
n=C.add(X,'LOAD',(8,0),'TOP'); C.replug(X,w4,1,C.lay('TOP',[(R.of(w4)[0],None)],C.spots(n,'AUTO','TOP',rr),.1),(n,'AUTO')); ck('plugged elsewhere',C.hosts(w4)==[w2,n] and linked(w4,n) and not linked(w4,b)); C.delete(X,[n]); ck('deleted, wire stays',w4.name in S.objects and C.hosts(w4)==[w2,None],C.hosts(w4))
# fluids by the same means
su=C.add(X,'SUPPLY',(0,10),'TOP'); pu=C.add(X,'PUMP',(3,10),'TOP'); ta=C.add(X,'TANK',(6,12),'TOP'); p1=join('PIPE',su,'AUTO',pu,'IN'); p2=join('PIPE',pu,'OUT',ta,'AUTO'); pc=join('CABLE',g,'AUTO',pu,'POWER'); ck('pump',[t[0] for t in C.terminals(pu,'TOP')]==['IN','OUT','POWER'] and linked(p1,pu) and linked(pu,p2) and linked(pc,pu) and pu.flow_part.powered); g.flow_part.volts=120; bpy.ops.flow_sim.run(); f=net.fluid_field; ck('water flows',f and row(p2)['flow']>1e-6,f and row(p2)['flow'],f and row(p2)['state'])
for pl in('FRONT','SIDE'): ck(pl,all(len(C.terminals(o,pl))>=1 and len(C.shape(o,pl).outline)>2 for o in C.parts(S) if not C.is_tube(o)))
t=time.perf_counter(); [C.shape(o,'TOP') if not C.is_tube(o) else C.route(o) for o in C.parts(S)]; t2=time.perf_counter(); s=C.Shift(X,[r],'TOP'); t3=time.perf_counter(); s.move(X,(0,.1,0),.1); t4=time.perf_counter(); s.end(X); print('ms: look',round(1000*(t2-t),2),'grab',round(1000*(t3-t2),1),'step',round(1000*(t4-t3),1),'let go',round(1000*(time.perf_counter()-t4),1))
print('BAD',bad)
