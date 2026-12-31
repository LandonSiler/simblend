"""Points added to a wire by hand, and parts that snap by their center, terminals or corners."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib,numpy as np
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; C,R=[importlib.import_module(P+n) for n in 'schematic routes'.split()]; S=bpy.context.scene; X=bpy.context; net=S.flow_net; net.live=False
z=lambda *p:np.array([(a,b,0.) for a,b in p]); A=[0,1]; same=lambda p,q:len(p)==len(q) and np.allclose(p[:,:2],np.array(q,float),atol=1e-6)
l=z((0,0),(10,0)); p,k=R.add_point(l,0,(4.2,.3),A,1); ck('point on the grid',k==1 and same(p,[(0,0),(4,0),(10,0)]),p[:,:2].tolist()); q,k=R.add_point(l,0,(4.2,.3),A); ck('point anywhere',same(q,[(0,0),(4.2,0),(10,0)]))
m=R.move_point(p,1,(0.2,2.9),A,1); ck('drag it',same(m,[(0,0),(4,3),(10,0)]),m[:,:2].tolist())
h=R.shift_stretch(p,1,(0,2),A,1); ck('half of a line moves alone',same(h,[(0,0),(4,0),(4,2),(10,2),(10,0)]),h[:,:2].tolist()); h=R.shift_stretch(p,0,(0,2),A,1); ck('the other half',same(h,[(0,0),(0,2),(4,2),(4,0),(10,0)]),h[:,:2].tolist())
c=z((0,0),(5,0),(5,5)); m=R.move_point(c,1,(2,1),A,1); ck('a corner stays square',all(min(abs(d[:2]))<1e-9 for d in np.diff(m,axis=0)) and any(np.allclose(q[:2],(7,1)) for q in m) and np.allclose(m[[0,-1]],c[[0,-1]]),m[:,:2].tolist())
u=z((0,0),(3,0),(3,4),(9,4),(9,0)); m=R.move_point(u,2,(1,1),A,1); ck('inner corner',same(m,[(0,0),(4,0),(4,5),(9,5),(9,0)]),m[:,:2].tolist())
v=z((0,0),(4,0),(10,0),(10,5)); e=R.carry_end(v,0,np.array((0,2.,0)),A,1); ck('a set point goes with its line',same(e,[(0,2),(4,2),(10,2),(10,5)]),e[:,:2].tolist()); e=R.carry_end(v,1,np.array((12.,5,0)),A,1); ck('and stays when the far end moves',same(e,[(0,0),(4,0),(12,0),(12,5)]),e[:,:2].tolist())
e=R.carry_end(z((0,0),(4,0),(10,0)),0,np.array((0,2.,0)),A,1); ck('straight wire turns',np.allclose(e[[0,-1],:2],[(0,2),(10,0)]) and all(min(abs(d[:2]))<1e-9 for d in np.diff(e,axis=0)),e[:,:2].tolist())
# snapping
s=C.add(X,'SOLAR',(0.03,0.02),'TOP'); g=.1; on=lambda p:np.abs(np.asarray(p)-np.round(np.asarray(p)/g)*g).max()<1e-4
for kind in('CENTER','TERMINALS','CORNERS','CLOSEST'):
    a=C.anchors(s,'TOP',kind); step,at=C.onto(a,np.array((.337,.151)),g); sh=C.Shift(X,[s],'TOP'); sh.move(X,(*step,0),g); sh.end(X); b=C.anchors(s,'TOP',kind); ck('snaps by '+kind.lower(),any(on(p) for p in b) and abs(step-(.337,.151)).max()<=.0501 and len(a)=={'CENTER':1,'TERMINALS':4,'CORNERS':4,'CLOSEST':9}[kind],len(a),np.round(step,3))
ck('free',np.allclose(C.onto(a,(.337,.151),0)[0],(.337,.151)))
# a wire in 3D with a point, a branch on it, undone
q=C.add(X,'BATTERY',(0,5),'TOP'); m=C.add(X,'MOTOR',(4,5),'TOP'); r=C.thick(S,'CABLE',[q,m]); w=C.wire(X,'CABLE',C.lay('TOP',C.spots(q,'AUTO','TOP',r),C.spots(m,'AUTO','TOP',r),g),(q,'AUTO'),(m,'AUTO')); old=C.length(w)
pts,k=R.add_point(C.route(w)[0],0,(2,5),A,g); sh=C.Shift(X,[],'TOP'); sh.give(X,{w:pts}); n=len(C.route(w)[0]); sh.give(X,{w:R.move_point(pts,k,(0,1),A,g)}); sh.end(X); ck('3D wire bends at it',n==len(pts) and C.length(w)>old+.3 and C.hosts(w)==[q,m],n,round(old,2),round(C.length(w),2),C.hosts(w))
sh=C.Shift(X,[],'TOP'); sh.give(X,{w:np.delete(C.route(w)[0],k,0)}); sh.end(X); ck('taken away',abs(C.length(w)-old)<.01)
# a branch stays straight when its wire moves on the grid
b=C.add(X,'BUZZER',(2,3),'TOP'); y=float(C.route(w)[0][0][1]); u=C.wire(X,'CABLE',C.lay('TOP',[(np.array((2,y,C.route(w)[0][0][2])),None)],C.spots(b,'AUTO','TOP',r),g),(w,'AUTO'),(b,'AUTO')); sh=C.Shift(X,[q],'TOP'); sh.move(X,(.3,.3,0),g); sh.end(X); e=C.route(u)[0]; ck('branch stays straight',all(min(abs(d[:2]))<1e-6 for d in np.diff(e,axis=0)) and C.hosts(u)[0]==w and min(np.linalg.norm(p-e[0]) for p in R.dense(C.route(w)[1],.005))<.02,e[:,:2].round(3).tolist(),C.route(w)[0][:,:2].round(2).tolist())
# the depth of the view is never touched
n=0; rng=np.random.default_rng(3)
for pl,ax in (('TOP',[0,1]),('FRONT',[0,2]),('SIDE',[1,2])):
    k=3-sum(ax)
    def dp(*rows): o=np.zeros((len(rows),3)); o[:,ax[0]],o[:,ax[1]],o[:,k]=np.array(rows,float).T; return o
    w1=dp((0,0,1),(4,0,1),(4,3,1),(8,3,1)); w2=dp((0,0,0),(0,0,2),(4,0,2),(4,3,2),(8,3,2),(8,3,0)); 
    for nm,w in (('level',w1),('riser',w2)):
        ds=set(w[:,k]); sq=lambda q:all(min(abs(d[ax]))<1e-6 for d in np.diff(q,axis=0)); rows=[]
        for j in range(len(w)-1):
            if not R._deep(w[j],w[j+1],ax): rows.append(R.shift_stretch(w,j,(1,1),ax,1.))
        for j in range(1,len(w)-1): rows.append(R.move_point(w,j,(1,1),ax,1.))
        for e in (0,1):
            for d in ((1,0),(0,1),(1,1),(-2,-1)): q=w[-e].copy(); q[ax]+=d; rows.append(R.carry_end(w,e,q,ax,1.)); rows.append(('F',R.carry_end(w,e,q,ax,0.)))
        rows+=[R.squared(w+0,ax,1.),('F',R.smooth(w,(4,1),3,ax)),('F',R.push(w,(4,1),(1,1),3,ax))]
        off=[]
        for i,q in enumerate(rows):
            free=isinstance(q,tuple); q=q[1] if free else q; mid=[p[k] for p in q]
            if not (min(ds)-1e-9<=min(mid) and max(mid)<=max(ds)+1e-9) or not free and (not all(min(abs(m-v) for v in ds)<1e-9 for m in mid) or not sq(q)) or abs(q[0][k]-w[0][k])+abs(q[-1][k]-w[-1][k])>1e-9: off.append((i,q.round(2).tolist()))
        ck(f'depth stays {pl} {nm}',not off,len(rows),off[:2])
print('BAD',bad)
