"""Where the end of a wire goes on another wire: onto the grid, or steps of that size along it."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib,numpy as np
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; C,R,V=[importlib.import_module(P+n) for n in 'schematic routes schematic_view'.split()]; S=bpy.context.scene; X=bpy.context; net=S.flow_net; net.live=False
A=[0,1]; z=lambda *p:np.array([(a,b,.5) for a,b in p],float)
def t(p,at,soft=False,loose=(0,0),g=.1): q=R.notch(p,R.rounded(p,.01,soft),np.array(at,float),A,g,soft,loose); ck('on the wire',R.nearest(R.rounded(p,.01,soft),q)[2]<1e-9); return q
def is_(n,q,*want): ck(n,min(np.abs(q-(*w,.5)).max() for w in want)<1e-6,q.round(4).tolist())
w=z((0,0),(1,0)); is_('a wire on the grid',t(w,(.43,.02)),(.4,0)); is_('beside its end',t(w,(.01,0)),(.1,0)); is_('a loose end',t(w,(.01,0),loose=(1,0)),(0,0)); is_('no grid',t(w,(.43,.02),g=0),(.43,0))
w=z((.03,.04),(1.03,.04)); is_('a wire between the lines',t(w,(.47,.02)),(.5,.04)); is_('its first line',t(w,(.02,.02)),(.1,.04))
w=z((0,0),(.5,0),(.5,.5)); is_('before a corner',t(w,(.42,.01)),(.4,0)); is_('after it',t(w,(.51,.33)),(.5,.3)); q=t(w,(.495,.005)); ck('in it',np.abs(q[:2]-(.5,0)).max()<.02,q.round(4).tolist())
w=z((0,0),(1,.5)); far=lambda q,k:float(np.linalg.norm(q-w[k])/.1)
for at,k in(((.33,.16),0),((.87,.43),1),((.05,.02),0)): n=far(t(w,at),k); ck('slanted: whole steps from the nearer end',abs(n-round(n))<1e-6 and n>.5,round(n,4))
is_('slanted, through a crossing',t(z((0,0),(1,1)),(.33,.3)),(.3,.3))
w=z((0,0),(.43,.31),(1,.02)); l=R.rounded(w,.01,True); q=t(w,(.33,.25),True); u=R.nearest(l,q)[1]/.1; u2=R.lengths(l)[-1]/.1-u; ck('a curve',min(abs(u-round(u)),abs(u2-round(u2)))<1e-6,round(u,4),round(u2,4))
w=z((.02,.03),(.06,.03)); q=t(w,(.03,.03)); is_('a very short one',q,(.04,.03))
w=np.array([(0,0,0),(0,0,2),(1,0,2),(1,0,0)],float); q=R.notch(w,R.rounded(w,.01),np.array((.52,.0)),A,.1); ck('depth stays',np.abs(q-(.5,0,2)).max()<1e-6,q.tolist())
# as the mouse does it, in every view
class Eye:
    ui=1.; z=500.
    def to(s,x,y): return x*s.z,y*s.z
    def back(s,x,y): return x/s.z,y/s.z
    def line(s,p): return np.asarray(p)[:,C.axes_of(V.now['plane'])]*s.z
b=C.add(X,'BATTERY',(0,0),'TOP'); m=C.add(X,'MOTOR',(2,0),'TOP'); r=C.thick(S,'CABLE',[b,m]); net.sheet_lock=True; net.sheet_grid=.1
w=C.wire(X,'CABLE',C.lay('TOP',C.spots(b,'AUTO','TOP',r),C.spots(m,'AUTO','TOP',r),.1),(b,'AUTO'),(m,'AUTO')); line=C.route(w)[1]; mid=line[len(line)//2] if len(line)>2 else line.mean(0)
V.now['plane']='TOP'; e=Eye(); k=int(np.linalg.norm(np.diff(line,axis=0),axis=1).argmax()); at=line[k]*.37+line[k+1]*.63; hit=V.landing(S,e,*e.to(*at[:2]),'CABLE')
ck('landing',hit[0]==w and R.nearest(line,hit[2][0][0])[2]<1e-6 and min(abs(c/.1-round(c/.1)) for c in hit[2][0][0][:2])<1e-4,at.round(3).tolist(),hit[2][0][0].round(4).tolist())
net.sheet_lock=False; hit2=V.landing(S,e,*e.to(*at[:2]),'CABLE'); ck('free when it is not locked',np.abs(hit2[2][0][0]-at).max()<1e-6); net.sheet_lock=True
z_=C.add(X,'BUZZER',(1,1),'TOP'); r=C.thick(S,'CABLE',[w,z_]); u=C.wire(X,'CABLE',C.lay('TOP',hit[2],C.spots(z_,'AUTO','TOP',r),.1),(w,'AUTO'),(z_,'AUTO')); ck('a wire from there',C.hosts(u)==[w,z_] and frozenset((u,w)) in C.touches(S),C.hosts(u))
print('BAD',bad)
