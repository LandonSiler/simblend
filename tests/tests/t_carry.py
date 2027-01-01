"""Cables that follow: the compiled part and Python agree, and only what hangs on a moved part is looked at."""
import sys,bpy,importlib
import numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[-1] if sys.argv[-1].endswith('.zip') else sys.argv[1],repo='user_default',enable_on_install=True)
D='bl_ext.user_default.flow_sim'; C=bpy.context; S=C.scene; net=S.flow_net
m=lambda n: importlib.import_module(D+'.'+n); core,anchor,geometry,look,mods,model=[m(x) for x in('core','anchor','geometry','look','modules','model')]
bad=0
def ok(x,t):
    global bad; bad+=not x; print('ok ' if x else 'BAD',t)
ok(core.lib is not None,'compiled part '+core.why)
rng=np.random.default_rng(5); worst=[0,0,0]; lib=core.lib
for n in (2,3,5,17,60):
    for turn in range(12):
        path=np.cumsum(rng.normal(size=(n,3)),0)*10**rng.uniform(-3,1); now=path+rng.normal(size=(n,3))*.2*np.abs(path).max()
        if turn==3 and n>3: path[2]=path[1]
        if turn==4: path=np.linspace(0,1,n)[:,None]*np.array((0,0,2.)); now=path*(1,1,-1)
        pts=path[rng.integers(0,n,200)]+rng.normal(size=(200,3))*.1*np.abs(path).max(); big=np.abs(path).max()
        for which,f in enumerate((lambda: anchor._carry(pts,path,now),lambda: geometry.projects(path,pts)[1],lambda: np.concatenate(look._frames(path,48)[:3]))):
            core.lib=lib; a=f(); core.lib=None; b=f(); core.lib=lib; d=np.abs(a-b).max()/big
            if which==0 and d>1e-6:     # two spots equally close, so either is right
                d=np.median(np.abs(a-b))/big
            worst[which]=max(worst[which],d)
ok(max(worst)<1e-6,f'compiled = Python for carried points, distances and frames: {worst}')
tags=m('tags'); same=True; gone=0
for turn in range(60):
    n=int(rng.integers(1,120)); labels=[]; sizes=[]
    for i in range(n):
        fixed=rng.random()<.1; k=1 if fixed else int(rng.integers(1,5)); labels.append((rng.uniform(-50,1000),rng.uniform(-50,700),-2 if fixed else int(rng.integers(-1,7)),k))
        w,h=rng.uniform(40,200),rng.uniform(20,90); sizes+=[(w*.8**j,h*.6**j,7 if j==0 else 2) for j in range(k)]
    a=tags._arranged(labels,sizes,(0,0,960,640),14.0); core.lib=None; b=tags._arranged(labels,sizes,(0,0,960,640),14.0); core.lib=lib
    for x,y in zip(a,b): same&=x[0]==y[0] and (x[0]<0 or np.allclose(x,y)); gone+=x[0]<0
ok(same and gone>100,f'labels find the same places ({gone} without room)')
R=[k for k,_ in m('modules_view').listed()]
for i,k in enumerate((10,2,14)): mods.add(R[k],S,(9*i,0,0))
upd=C.view_layer.update; upd(); anchor.capture(S); upd(); upd()
parts=model.network_parts(S); tubes=anchor._tubes(S)
def gap(): return max([0]+[float(np.linalg.norm(anchor.spot_on(t.part,t.spot)-e)) for o in tubes for t,e in zip(anchor._ties(o.flow_part),anchor._ends(o)) if t.part and not (t.part.flow_part.role in model.TUBES and anchor._mutual(o,t.part))])
print('tubes',len(tubes),'gap',gap()); start=gap()
count=[0]; reach=anchor._reach
def counted(o): count[0]+=1; return reach(o)
anchor._reach=counted
hosts=[o for o in parts if o.flow_part.role not in model.TUBES and any(t.part==o for c in tubes for t in anchor._ties(c.flow_part))]
worst,most=0,0
e0=[np.array(anchor._ends(c)) for c in tubes]; hosts[0].location.x+=.5; upd_old=gap(); anchor._state['busy']=True; upd(); stuck=gap()>.1; anchor._state.update(busy=False,all=True); upd(); o_=hosts[0]; o_.location.x+=1e-3; upd(); o_.location.x-=1e-3; upd(); print('after',gap(),max(np.abs(np.array(anchor._ends(c))-e).max() for c,e in zip(tubes,e0))); hosts[0].location.x-=.5; upd()
for o in hosts:
    x=o.location.copy()
    for k in range(3): count[0]=0; o.location.x+=.03; o.location.z+=.02; upd(); most=max(most,count[0]); worst=max(worst,gap())
    o.location=x; upd(); worst=max(worst,gap())
ok(stuck and worst<1e-4+start,f'every end stays at its spot, worst {worst:.2e}'); ok(0<most<len(tubes)/2,f'at most {most} of {len(tubes)} cables looked at')
count[0]=0; S.frame_set(5); S.frame_set(6); ok(count[0]==0,f'nothing looked at on a frame where nothing moves ({count[0]})')
o=hosts[0]; x=o.location.x; o.keyframe_insert('location',frame=10); o.location.x+=.2; o.keyframe_insert('location',frame=20); S.frame_set(10); S.frame_set(15); a=o.location.x; g=gap(); S.frame_set(20)
ok(a>x+.05 and max(g,gap())<1e-4+start,f'an animated part takes its cables along ({g:.1e}, {gap():.1e})')
o.animation_data_clear(); o.location.x=x; upd()
t=next(c for c in tubes if anchor.tied(c)); before=t.location.copy(); t.location.y+=.3; upd(); ok(abs(t.location.y-before.y-.3)<1e-6 and np.linalg.norm(np.array(anchor._ends(t)[0])-anchor.spot_on(*[(e.part,e.spot) for e in anchor._ties(t.flow_part) if e.part][0]))>.05,'a cable moved by hand stays where it was put')
print('BAD',bad)
