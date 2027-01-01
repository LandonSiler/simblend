"""The compiled part against the Python it stands for: random networks, and every module."""
import sys,bpy,importlib,time
import numpy as np
bpy.ops.extensions.package_install_files(filepath='/tmp/t/simblend-0.48.0.zip',repo='user_default',enable_on_install=True)
D='bl_ext.user_default.flow_sim'; C=bpy.context; bad=0; m=lambda n: importlib.import_module(D+'.'+n)
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x,flush=True)
core,solver,model,mods,live=m('core'),m('solver'),m('model'),m('modules'),m('live'); C.scene.flow_net.live=False
ck('loaded',core.lib is not None,core.why,core.where)
rng=np.random.default_rng(5)
def net(kind):
    f=rng.random()<.5; w=solver.Network('FLUID' if f else 'ELECTRIC'); n=int(rng.integers(2,60)); w.node(0.0)
    for k in range(n): w.node(float(rng.uniform(0,3e5 if f else 24)) if rng.random()<.1 else None)
    links=[(k,int(rng.integers(0,k))) for k in range(1,n+1) if rng.random()<.97]+[tuple(rng.integers(0,n+1,2).tolist()) for _ in range(int(rng.integers(0,n)))]
    for i,j in links:
        if rng.random()<.5: i,j=j,i
        r=rng.random(); kw={}
        if f:
            if r<.6: kw=dict(pipe=(rng.uniform(.1,20),rng.uniform(.01,.1),rng.uniform(1e-6,1e-4)),b=rng.uniform(0,1e7))
            elif r<.8: kw=dict(a=10**rng.uniform(2,5))
            else: kw=dict(a=1e2,offset=-rng.uniform(0,2e5),most=rng.uniform(1e-4,1e-2),least=0)
        else:
            if r<.6: kw=dict(a=10**rng.uniform(-4,5))
            elif r<.8: kw=dict(a=10**rng.uniform(-3,1),offset=-rng.uniform(0,24),most=rng.uniform(.1,30),least=-rng.uniform(0,5))
            elif r<.9: kw=dict(a=.1,offset=.7,least=0)          # a diode
            elif r<.95: kw=dict(a=1e9)
            else: kw=dict(a=.01,gain=rng.uniform(.3,3))
        w.branch(i,j,**kw)
    return w
def both(fn):
    out=[]
    for on in (True,False):
        core.wanted=on; t=time.perf_counter(); r=fn(); out.append((time.perf_counter()-t,r))
    core.wanted=True; return out
worst=[]; un=[0,0]; tt=[0,0]; agree=0
for k in range(3000):
    w=net(0)
    if not w.count(): continue
    def go(): w.q=None; h,q=w.solve(); return h.copy(),q.copy(),w.ok,w.seep.copy(),w.facing(h,q,[0])
    (ta,a),(tb,b)=both(go); tt[0]+=ta; tt[1]+=tb; un[0]+=not a[2]; un[1]+=not b[2]
    if a[2] and b[2]:
        sh,sq=max(np.abs(b[0]).max(),1),max(np.abs(b[1]).max(),1e-3); worst.append((np.abs(a[0]-b[0]).max()/sh,np.abs(a[1]-b[1]).max()/sq,k))
        fa,fb=a[4],b[4]; g=np.isfinite(fa)&np.isfinite(fb); worst[-1]+=((np.abs(fa-fb)[g]/(np.abs(fb[g])+1e-3)).max(initial=0),(np.isfinite(fa)!=np.isfinite(fb)).sum())
w=np.array(worst); print('networks',len(w),'unsettled',un,'seconds',np.round(tt,2)); print('head 50/99/max',np.quantile(w[:,0],[.5,.99,1]),'\nq',np.quantile(w[:,1],[.5,.99,1]),'\nfacing',np.quantile(w[:,3],[.5,.99,1]),'inf differs',int(w[:,4].sum())); print('worst',w[np.argsort(-w[:,1])[:5]],w[np.argsort(-w[:,3])[:5]])
ck('networks agree',np.quantile(w[:,1],.95)<1e-5 and abs(un[0]-un[1])<4)
# odd input must never stop Blender
t=time.perf_counter(); odd=np.array([np.nan,np.inf,-np.inf,0,-1,1e300,-1e300,1e-300,3.7]); said=set()
for k in range(4000):
    n,c=int(rng.integers(1,30)),int(rng.integers(1,60)); rows=np.column_stack((rng.integers(0,n,(c,2)),rng.uniform(0,9,(c,2)),rng.uniform(-9,9,c),np.full(c,np.inf),np.full(c,-np.inf),np.ones(c))).astype(float)
    for _ in range(int(rng.integers(0,6))): rows[rng.integers(0,c),rng.integers(0 if k%3 else 2,8)]=rng.choice(odd)
    pipes=(rng.integers(-1 if k%5==0 else 0,c,3).astype(np.int32),np.where(rng.random((3,3))<.1,rng.choice(odd,(3,3)),.1)); h,q=rng.uniform(0,9,n),np.where(rng.random(c)<.05,np.nan,1.); known=(rng.random(n)<.2).astype(np.uint8)
    r=core.newton(bool(k%2),rows,pipes,rng.choice([1000.,0,np.nan]),1e-3,known,h,q); said.add(None if r is None else r[0]); core.facing(False,rows,pipes,1e3,1e-3,known,np.zeros(n),np.ones(c),np.zeros(c,np.uint8))
    nf,np_=int(rng.integers(1,5)),0; 
ck('odd input',said=={None,True,False},said)
for n in (700,4000):
    w=solver.Network('ELECTRIC'); w.node(0.0); [w.node() for _ in range(n)]
    for k in range(1,n+1): w.branch(k,max(k-int(rng.integers(1,4)),1) if k%50 else 0,a=rng.uniform(.01,1)); w.branch(k,0,a=rng.uniform(10,1e4))
    w.branch(0,1,a=.1,offset=-12)
    t=time.perf_counter(); h,q=w.solve(); a=1000*(time.perf_counter()-t); w.q=None; t=time.perf_counter(); h,q=w.solve(); b=1000*(time.perf_counter()-t); t=time.perf_counter(); w.facing(h,q); ck(f'{n} nodes',w.ok and abs(np.bincount(w.i,q,n+1)-np.bincount(w.j,q,n+1))[1:].max()<1e-6,'first %.1f ms, then %.1f, resistances %.1f'%(a,b,1000*(time.perf_counter()-t)),'memory',len(core._work)>>10,'KB')
w=solver.Network('ELECTRIC'); w.node(0.0); [w.node() for _ in range(600)]
for k in range(1,601): w.branch(k,k-1 if k>1 else 0,a=.1); w.branch(k,0,a=100.)
w.branch(0,1,a=.1,offset=-12)
def go(): w.q=None; h,q=w.solve(); return w.facing(h,q)
(a,_),(b,_)=both(go); (a,_),(b,_)=both(go); print('600 nodes: %.2f ms, Python %.0f ms'%(1000*a,1000*b))
# chemistry of water
R=m('reactor'); names=list(R.FAMILIES); worst=[0,0]; tt=[0,0]
for k in range(300):
    some=sorted(rng.choice(len(names),int(rng.integers(2,min(12,len(names)))),replace=False).tolist()); cells=int(rng.integers(1,12)); tot=10**rng.uniform(-9,-.3,(cells,len(some)))*(rng.random((cells,len(some)))<.8); cel=rng.uniform(0,90,cells); ion=None if k%2 else rng.uniform(0,.5,cells)
    def go():
        a=R.Water([names[x] for x in some]); a.setup(cel); ph,c=a.solve(tot,None,ion); ph2,c2=a.balance(tot*1.1,ph); return ph,c,a.last,a.tied,a.base,a.grip,ph2,c2
    (ta,a),(tb,b)=both(go); tt[0]+=ta; tt[1]+=tb
    worst=[max(worst[0],np.abs(a[0]-b[0]).max(),np.abs(a[6]-b[6]).max()),max(worst[1],*(np.abs(x-y).max(initial=0) for x,y in zip(a,b)))]
print('water: worst pH, worst of all',worst,np.round(tt,2)); ck('water agrees',worst[0]<1e-5 and worst[1]<1e-4)
# every module
READY=[k for k,_ in m('modules_view').listed()]; only=sys.argv[2:] 
for key in READY:
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    live.drop(); mods.add(key,C.scene,(0,0,0)); C.view_layer.update(); out=[]
    for on in (True,False):
        core.wanted=on; S=model.Simulation(C); S.begin(); t=time.perf_counter()
        for f in range(24): S.step(f)
        out.append((1000*(time.perf_counter()-t)/24,S))
    core.wanted=True; off=[0.0]
    for d in ('ELECTRIC','FLUID'):
        for what in ('table','head','pins','conc'):
            a,b=(s.record[d][what] for _t,s in out)
            if len(a) and np.size(a[0]):
                try: a,b=np.array(a,float),np.array(b,float)
                except Exception: continue
                a,b=np.nan_to_num(a,posinf=1e9),np.nan_to_num(b,posinf=1e9)
                size=np.maximum(np.abs(b).max(axis=tuple(range(b.ndim-1)),keepdims=True),1e-3); gap=np.abs(a-b)/size; off.append(float(gap.max()))
    ck(key,max(off)<1e-3,'%.1e'%max(off),'ms a frame %.2f was %.2f'%(out[0][0],out[1][0]),'unsettled',out[0][1].unsettled,out[1][1].unsettled)
p=C.preferences.addons[D].preferences; p.native=False; ck('switched off',not core.wanted and core.newton(False,np.zeros((1,8)),None,1,1,np.zeros(1,np.uint8),np.zeros(1),np.zeros(1)) is None,core.text()); p.native=True; ck('on again',core.wanted,core.text())
keep=core.NAMES; core.NAMES={}; ck('a system without it',not core.load() and core.lib is None,core.text()); S=model.Simulation(C); S.begin(); S.step(0); core.NAMES=keep; ck('back',core.load())
import tempfile,os; os.environ['LOCALAPPDATA']=os.environ['XDG_CACHE_HOME']=tempfile.mkdtemp(); q=core._copy(core.where if sys.platform!='win32' else os.path.join(core.HERE,core.NAMES[('win32','amd64')])); open(os.path.join(core.home(),'old'),'w').close(); os.utime(q); r=core._copy(q); ck('copied',os.path.dirname(q)==core.home() and os.path.isfile(r),os.path.basename(q))
import gpu,struct          # how long the graphics card takes only to get numbers and to give them back
if hasattr(gpu,'init'): gpu.init()
try:
    print('card',gpu.platform.renderer_get(),gpu.platform.backend_type_get())
    i=gpu.types.GPUShaderCreateInfo(); i.local_group_size(64); i.image(0,'R32F','FLOAT_2D','a',qualifiers={'READ'}); i.image(1,'R32F','FLOAT_2D','b',qualifiers={'WRITE'}); i.compute_source('void main(){ivec2 p=ivec2(gl_GlobalInvocationID.x%1024u,gl_GlobalInvocationID.x/1024u); imageStore(b,p,imageLoad(a,p)*2.0);}'); sh=gpu.shader.create_from_info(i)
    for rows_ in (1,64,1024):
        x=np.ones((rows_,1024),np.float32); took=[]
        for _ in range(12):
            t=time.perf_counter(); a=gpu.types.GPUTexture((1024,rows_),format='R32F',data=gpu.types.Buffer('FLOAT',1024*rows_,x.ravel())); b=gpu.types.GPUTexture((1024,rows_),format='R32F'); sh.bind(); sh.image('a',a); sh.image('b',b); gpu.compute.dispatch(sh,16*rows_,1,1); y=np.array(b.read(),dtype=np.float32); took.append(1000*(time.perf_counter()-t))
        print('card: %7d numbers there and back %.3f ms'%(1024*rows_,np.median(took)),float(y.max()),flush=True)
except Exception as e: print('no card here:',e)
print('BAD',bad)
