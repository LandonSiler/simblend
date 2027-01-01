"""Circuits that don't touch must not change each other: each in one scene with others gives the numbers that it gives alone."""
import sys,bpy,importlib,time
import numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[-1],repo='user_default',enable_on_install=True)
D='bl_ext.user_default.flow_sim'; C=bpy.context
m=lambda n: importlib.import_module(D+'.'+n)
mods,model,live=m('modules'),m('model'),m('live')
READY=[k for k,_ in m('modules_view').listed()]
C.scene.flow_net.live=False
bpy.types.WindowManager.flow_brains.clear()       # else a board changes from its rules to its compiled program somewhere in the middle
bad=0; SPEED=1.0       # a module brings its own speed along
def ok(name,good,more=''):
    global bad; bad+=not good; print('ok ' if good else 'BAD',name,more,flush=True)
def run(ids,frames=30):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    live.drop(); made=[]
    for i,k in enumerate(ids):
        before=set(bpy.data.objects); mods.add(READY[k],C.scene,(9*i,0,0)); made.append(sorted((o.name for o in set(bpy.data.objects)-before)))
    n=C.scene.flow_net; n.time_scale,n.substeps=SPEED,2; C.view_layer.update(); C.scene.frame_end=frames
    S=model.Simulation(C); S.begin(); t=time.perf_counter()
    for f in range(frames): S.step(f)
    ms=(time.perf_counter()-t)/frames*1000
    names=list(S.parts['ELECTRIC'])
    rec=S.record['ELECTRIC']
    return S,names,np.array(rec['table'],float),np.array(rec['state'],float),np.array(rec['pins'],float),[(p.obj.name,leg) for p,leg,_ in S.legs()],made,ms
# places of the parts, since names get numbers when there is more than one
ELECTRIC=list(range(0,14))+[18,22,23,24,25,27]
def pair(ids,frames=30):
    alone=[run([k],frames) for k in ids]
    S,names,table,state,pins,legs,made,ms=run(ids,frames)
    print('   circuits',len(S.circuits),'ms a frame',round(ms,1),'alone',[round(a[-1],1) for a in alone],'unsettled',S.unsettled,sum(a[0].unsettled for a in alone))
    at=leg=0
    for k,a in zip(ids,alone):
        n,l=a[2].shape[1],a[4].shape[1] if a[4].ndim==3 else 0
        mine,ref=table[:,at:at+n],a[2]
        size=np.maximum(np.abs(ref).max(axis=(0,1)),1e-6)
        off=(np.abs(np.nan_to_num(mine-ref,posinf=0,neginf=0))/size).max()
        s1,s0=state[:,at:at+n],a[3]; off2=(np.abs(s1-s0)/np.maximum(np.abs(s0).max(axis=0),1e-6)).max() if s0.size else 0
        p1,p0=(pins[:,leg:leg+l],a[4]) if l else (np.zeros(1),np.zeros(1))
        with np.errstate(all='ignore'): off3=np.nanmax(np.abs(np.where(np.isfinite(p0),p1-p0,0))/np.maximum(np.abs(np.where(np.isfinite(p0),p0,0)).max(axis=(0,1)),1e-6)) if l else 0
        ok(f'{READY[k]} in {ids}',off<1e-4 and off2<1e-3 and off3<1e-3,f'table {off:.1e} state {off2:.1e} pins {off3:.1e}')
        at+=n; leg+=l
pair([2,0,8]); pair([4,10,2]); pair([5,11,9,3]); pair([12,6,0]); pair([1,13,7,10,12]); pair([22,23,24])
S,*_,ms=run([2,3,4,7,8,9,10,11]*3,8); print('mix of 24 circuits, ms a frame',round(ms,1),len(S.circuits))
print('BAD',bad)
