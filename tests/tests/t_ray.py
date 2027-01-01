"""The oscilloscope works out each circuit by itself: beside others it shows what it shows alone."""
import sys,bpy,importlib,time,os,types
import numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[-1],repo='user_default',enable_on_install=True)
D='bl_ext.user_default.flow_sim'; C=bpy.context
m=lambda n: importlib.import_module(D+'.'+n)
mods,model,live,scope,slow=m('modules'),m('model'),m('live'),m('scope'),m('slow')
READY=[k for k,_ in m('modules_view').listed()]
C.scene.flow_net.live=False
bpy.types.WindowManager.flow_brains.clear()
bad=0
def ok(name,good,more=''):
    global bad; bad+=not good; print('ok ' if good else 'BAD',name,more,flush=True)
old=None
if os.path.exists('/tmp/v/scope_old.py') and os.environ.get('OLD'):      # the version before, to compare
    old=types.ModuleType(D+'.scope_old'); old.__package__=D; exec(compile(open('/tmp/v/scope_old.py').read(),'old','exec'),old.__dict__)
    def links(self,q,dt): return model._whole(self._settling_links(q,dt))
    model.Simulation._settle_links=links
def scene(ids):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    live.drop()
    for i,k in enumerate(ids): mods.add(READY[k],C.scene,(9*i,0,0))
    n=C.scene.flow_net; n.time_scale,n.substeps=1.0,2; C.view_layer.update(); C.scene.frame_end=60
    S=model.Simulation(C); S.begin()
    for f in range(8): S.step(f)
    return S.state()
def sim_of(state):
    S=model.Simulation(C); S.begin(); S.adopt(state); return S
def look(state,which=scope,n=None):
    S=sim_of(state); t=time.perf_counter(); out,dt,hertz=which.trace(S,2,0.1,160,2); return out,dt,hertz,(time.perf_counter()-t)*1000,S
def off(a,b): return float((np.abs(a-b)/np.maximum(np.abs(b).max(axis=(0,1),keepdims=True),1e-4)).max())
ALL=[0,2,3,4,5,7,8,10,11,12,13,22,24]
for k in ALL if old else ():
    s=scene([k]); a,b=look(s),look(s,old); ok('as before '+READY[k],a[1:3]==b[1:3] and off(a[0],b[0])<1e-4,f'{off(a[0],b[0]):.1e} ms {a[3]:.0f} was {b[3]:.0f} {a[2]:g} Hz')
for ids in ([2,0,8],[11,12],[11,12,7,3],[4,7,8],[5,2,10]):
    alone=[look(scene([k])) for k in ids]; s=scene(ids); all_=look(s); was=look(s,old) if old else None
    print('  ',ids,len(all_[4].circuits),f'circuits, {all_[2]:g} Hz, ms {all_[3]:.0f}',f'was {was[3]:.0f}' if was else '','alone',[round(a[3]) for a in alone])
    at=0
    for k,a in zip(ids,alone):
        n=a[0].shape[1]; mine=all_[0][:,at:at+n]; at+=n
        if a[1:3]==all_[1:3]: ok(f'{READY[k]} in {ids}',off(mine,a[0])<1e-5,f'{off(mine,a[0]):.1e}')
        elif not a[2]: ok(f'{READY[k]} in {ids}, steady',off(mine[-1:],a[0][-1:])<2e-3,f'{off(mine[-1:],a[0][-1:]):.1e}')
    if was: print('   against before',f'{off(all_[0],was[0]):.1e}')
# slow motion, which puts the circuits together at every step
if 1:
    s=scene([4,7,11]); ids=[4,7,11]
    def cycle(s):
        S=sim_of(s); rows=[]
        def watch(network,head,q,dt):
            kept,S.pulses=S.pulses,[]; S._save('ELECTRIC',network,head,q,dt); S.pulses=kept
        for _ in scope.tracing(S,1,.1,60,2,watch): pass
        return np.array(S.record['ELECTRIC']['table'],float),np.array(S.record['ELECTRIC']['pins'],float),np.array(S.record['ELECTRIC']['q'])
    t,p,q=cycle(s); a=cycle(scene([4])); n=a[0].shape[1]
    ok('slow motion',t.shape[0]==a[0].shape[0] and off(t[:,:n],a[0])<1e-5,f'{off(t[:,:n],a[0]):.1e}'); ok('its pins',np.abs(np.nan_to_num(p[:,:a[1].shape[1],:3]-a[1][:,:,:3])).max()<1e-5)
ids=[2,3,4,7,8,9,10,11]*3; s=scene(ids); S=look(s); print('24 circuits, ms',round(S[3]),f'was {look(s,old)[3]:.0f}' if old else '',f'{S[2]:g} Hz')
print('BAD',bad)
