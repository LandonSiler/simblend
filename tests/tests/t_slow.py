import sys,bpy,importlib,time
import numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; C=bpy.context; S=C.scene; net=S.flow_net; bad=0; L=M.live
def ck(t,ok,*a):
    global bad; bad+=not ok; print('ok  ' if ok else 'BAD ',t,*a)
def tick(n=1500):
    for _ in range(n):
        if L._tick()==0.25: break
        if L._state['calm'] and L._run and (not net.slow or (L._run.slow and L._run.slow.done)) and L._run.ready()>=S.frame_end-net.frame_start+1: break
for kind,frame in (('STEP DOWN',30),('AC BACKUP',20),('SOLAR POWER',20)):
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; S.frame_set(1); net.slow=False; net.live=False; M.clear(C); net.tree=None
    X.BUILD[kind](C); C.view_layer.update(); M.nodes.ensure(S); net.live=True; S.frame_end=60; tick()
    S.frame_set(frame); tick(); f=net.electric_field; run=L._run; before=np.array([v for v in M.display.table_of(f)[0][frame-1,:,0]])
    t=time.time(); print(bpy.ops.flow_sim.slow()); tick(); sl=run.slow; print('==',kind,'%.2fs'%(time.time()-t),M.slow.banner(S)); ck('ready',sl and sl.done)
    if kind=='SOLAR POWER': ck('nothing to slow',not sl.ready); bpy.ops.flow_sim.slow(); continue
    names=list(f['flow_part_names']); look=net.electric_carriers
    vals=[]; rides=[]
    n=len(sl.points.parts)+len(sl.routes.paths)
    for k in range(0,97,8):
        S.frame_set(frame+k); 
        a=np.empty(len(look.data.vertices),np.float32); look.data.attributes['look_b'].data.foreach_get('value',a); rides.append(a[:n].copy())
        c=np.empty(len(look.data.vertices),np.float32); look.data.attributes['look_d'].data.foreach_get('value',c)
        vals.append([M.readout(C,bpy.data.objects[x]) for x in names if bpy.data.objects[x].flow_part.role in ('CAPACITOR','RECTIFIER')]); print(k,vals[-1])
    rides=np.array(rides); print('moving routes',(np.ptp(rides,axis=0)>1e-4).sum(),'of',len(sl.routes.paths))
    for (r,name) in sl.routes.returns: print('  ground',sl.points.parts[sl.routes.owners[r]].obj.name,'share',sl.share[::30,r].round(3),'way',np.sign(sl.moved[::30,r]))
    q=sum(sl.routes.flows(sl.rec['q'])[:,r] for r,_ in sl.routes.returns); ck('ground adds up',abs(q).max()<1e-4*np.abs(sl.rec['q']).max()+1e-3,abs(q).max())
    t=time.time(); [S.frame_set(frame+k) for k in range(50)]; print('ms/frame',(time.time()-t)*20)
    # change a setting while slow
    r=[o for o in S.objects if o.flow_part.role in('LAMP','LOAD')][0]; r.flow_part.watts*=.5; tick(); end=time.time()+30
    while time.time()<end and not (L._run.slow and L._run.slow.ready and L._run.slow is not sl): tick(50); time.sleep(.02)      # a busy computer takes longer
    ck('still slow after an edit',L._run.slow and L._run.slow.ready and L._run.slow is not sl)
    r.flow_part.watts*=2; tick()
    bpy.ops.flow_sim.slow(); tick(3); after=M.display.table_of(f)[0][frame-1,:,0]; ck('back',S.frame_current==frame and not net.slow and M.display.live[f.name] is L._run); print(np.abs(after-before).max())
print('BAD',bad)
