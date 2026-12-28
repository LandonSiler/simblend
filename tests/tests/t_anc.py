import sys,bpy,importlib,numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; C=bpy.context; S=C.scene; net=S.flow_net; bad=0
def ck(t,v,*a):
    global bad; bad+=not v; print('ok ' if v else 'FAIL',t,*a)
[bpy.data.objects.remove(o) for o in list(bpy.data.objects)]
G=X.box(C,'G','GENERATOR',(0,0,0),(1,1,1),volts=12,max_amps=100); L=X.box(C,'L','LOAD',(3,0,0),(1,1,1),volts=12,watts=100)
W=X.tube(C,'W','CABLE',[(.45,0,0),(2.55,0,0)],.05); T=X.tube(C,'T','CABLE',[(1.5,0,-.02),(1.5,1.5,0)],.05); L2=X.box(C,'L2','LOAD',(1.5,2,0),(1,1,1),volts=12,watts=50)
net.frames=5
C.view_layer.update(); M.anchor.capture(S)
ck('ties',[o and o.name for o in M.anchor.tied(W)]==['G','L'],M.anchor.tied(W)); ck('t ties',{o.name for o in M.anchor.tied(T)}=={'W','L2'},M.anchor.tied(T))
def ohm(): return sum(1 for _ in ())
def run():
    s=M.run(C); p=s.parts['ELECTRIC']; return {n:(round(getattr(q,'length',0),3),round(getattr(q,'ohms',0),6)) for n,q in p.items()}, {n:s.record['ELECTRIC']['table'][-1][i][1] for i,n in enumerate(p)}
print(run())
from mathutils import Euler
L.location=(5,2,1); L.rotation_euler=(0,0,1.2); C.view_layer.update(); 
a,b=run(); print(a,b); ck('longer',a['W'][0]>4,a['W']); ck('amps',b['L']>5 and b['L2']>2,b); ck('T followed',abs(M.anchor._ends(T)[0]-M.anchor.spot_on(T.flow_part.tie_a.part,T.flow_part.tie_a.spot)).max()<1e-4)
sh=M.geometry.shape_of(W,C.evaluated_depsgraph_get()); print('dia',M.geometry.tube(sh)[1]); ck('same width',abs(M.geometry.tube(sh)[1]-.1)<.004)
L.location=(3,0,0); L.rotation_euler=(0,0,0); C.view_layer.update(); co=np.array([v.co for v in W.data.vertices]); print(np.ptp(co,axis=0)); ck('back',abs(np.ptp(co[:,0])-2.1)<1e-3)
# animated
L.keyframe_insert('location',frame=1); L.location=(6,0,3); L.keyframe_insert('location',frame=10); S.frame_set(10); C.view_layer.update()
co=np.array([v.co for v in W.data.vertices]); ck('animated',np.ptp(co[:,2])>2.5,np.ptp(co,axis=0)); S.frame_set(1)
# moving the cable itself releases
L.animation_data_clear(); W.location.z=5; C.view_layer.update(); M.anchor.capture(S); ck('released',not M.anchor.tied(W)); W.location.z=0; C.view_layer.update(); M.anchor.capture(S); ck('tied again',len(M.anchor.tied(W))==2)
# all together
for o in (G,L,W,T,L2): o.location.y+=3
C.view_layer.update(); co=np.array([v.co for v in W.data.vertices]); ck('rigid',abs(np.ptp(co[:,1])-.1)<1e-3)
# through part and lengths of every example
for k in ('WATER',) if 'WATER' in X.BUILD else ():
    pass
for k in X.BUILD:
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; M.clear(C); X.BUILD[k](C); C.view_layer.update()
    try: j0={frozenset((a.name,b.name)) for a,b,_,_ in M.model.touching(S)}; M.anchor.capture(S)
    except ValueError as e: print(k,e); continue
    ps=[o for o in M.model.parts_in(S) if o.flow_part.role not in M.model.TUBES]
    for i,o in enumerate(ps): o.location+=__import__('mathutils').Vector((.1*(i%3),.15*(i%2),.05*i))
    C.view_layer.update(); j1={frozenset((a.name,b.name)) for a,b,_,_ in M.model.touching(S)}
    ck('example '+k,j0<=j1,len(j0),[sorted(x) for x in j0-j1],[sorted(x) for x in j1-j0])
print('BAD',bad)
