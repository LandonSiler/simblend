"""Live with its own clock: the timeline stands still, nothing in the scene changes, the numbers are the same as along the timeline."""
import sys,bpy,importlib,time,math
import numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[-1] if sys.argv[-1].endswith('.zip') else sys.argv[1],repo='user_default',enable_on_install=True)
D='bl_ext.user_default.flow_sim'; C=bpy.context; S=C.scene; net=S.flow_net
m=lambda n: importlib.import_module(D+'.'+n); clock,live,mods,view,look,display,tags=[m(x) for x in('clock','live','modules','flow_view','look','display','tags')]
import os,tempfile; OUT=os.environ.get('OWN_OUT') or tempfile.mkdtemp(); bad=0
def ok(x,t):
    global bad; bad+=not x; print('ok ' if x else 'BAD',t,flush=True)
live._state['lazy']=False
R=[k for k,_ in m('modules_view').listed()]; print(list(enumerate(R)))
def scene(*ks):
    net.live=False; [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; live.drop()
    for i,k in enumerate(ks): mods.add(R[k],S,(9*i,0,0))
    C.view_layer.update(); C.view_layer.update(); net.live=True
def settle(t=40):
    end=time.time()+t
    while time.time()<end:
        live.tick()
        if live._run and live._run.sim and not live._run.next and live._run.ready()>live._spot(S)+30: return
PICK=(10,6)
scene(*PICK); clock.forced=False; live.refresh(S); time.sleep(1); live.drop(); net.live=False; net.live=True; live.refresh(S); S.frame_set(40); live._follow(S,None); old={d:np.array(live._run.records[d]['table'][:40]) for d in live._run.points}
names={d:[p.obj.name for p in live._run.points[d].parts] for d in live._run.points}
S.frame_set(1); live.drop(); net.live=False; net.live=True; clock.forced=True
ok(clock.own(S),'endless Live has its own clock'); settle(); run=live._run
ok(run.layers and set(run.layers)==set(run.points),f'layers {list(run.layers)}')
ok(all(o.get("flow_empty") and o.hide_viewport and not len(o.data.vertices) for o in (net.electric_field,net.electric_carriers)),'its objects are empty')
ok(not clock.playing(),'stands still at first'); bpy.ops.flow_sim.play(); ok(clock.playing() and S.frame_current==1,'plays without the timeline')
changed=[0]; fn=lambda s,d: changed.__setitem__(0,changed[0]+len([u for u in d.updates])); bpy.app.handlers.depsgraph_update_post.append(fn)
C.view_layer.update(); changed[0]=0; frames=[]; t=time.time()
while time.time()-t<4: clock.beat(); live.tick(); frames.append(clock.exact(S)); time.sleep(.005)
ok(S.frame_current==1 and 60<clock.frame(S)<110,f'after 4 s at frame {clock.frame(S)}'); ok(all(b>=a for a,b in zip(frames,frames[1:])),'never goes back')
C.view_layer.update(); print('changes of the scene meanwhile',changed[0]); bpy.app.handlers.depsgraph_update_post.remove(fn)
for d in old:
    now=np.array(run.records[d]['table'][:40]); w=np.unravel_index(np.abs(now-old[d]).argmax(),now.shape); print(w,names[d][w[1]],m('model').COLUMNS[w[2]],now[w],old[d][w]); ok(np.allclose(now,old[d],rtol=1e-9,atol=1e-12),f'{d}: same numbers as along the timeline {np.abs(now-old[d]).max():.1e}')
o=bpy.data.objects[names['ELECTRIC'][0]]; f=clock.frame(S)
ok(display.row_of(net.electric_field,o.name,f)==dict(zip(m('model').COLUMNS,run.records['ELECTRIC']['table'][f-1-run.base][0])),'readouts read its frame')
t1=run.tables('ELECTRIC')[0]; ok(np.array_equal(t1,np.array(run.records['ELECTRIC']['table'])),'table of all frames')
run.cut(20); run.compute(7); ok(np.array_equal(run.tables('ELECTRIC')[0],np.array(run.records['ELECTRIC']['table'])),'after going back')
clock.stop(); ok(not clock.playing(),'stops'); settle(); a=clock.exact(S); clock.beat(); ok(clock.exact(S)==a,'and stays')
net.look_back=1.0; ok(abs(clock.exact(S)-a+24)<1e-6 and abs(net.look_back-1)<1e-4,'looks back'); live.tick()
bpy.ops.flow_sim.restart(); ok(clock.frame(S)==1 and live._run.last==0 and live._run.ready()>0,'restarts')
# a timeline run is as it was
net.run_length='TIMELINE'; ok(not clock.own(S),'along the timeline when chosen'); settle(5); live.refresh(S); ok(not net.electric_field.get('flow_empty') and len(net.electric_field.data.vertices)>10 and not live._run.layers,'with its objects'); net.run_length='ENDLESS'; settle(); ok(net.electric_field.get('flow_empty') and live._run.layers,'and back')
# memory
net.memory=20; clock.start(); k=live.KEPT; live.KEPT=3; clock.start()
for _ in range(250): clock._now['last']-=.1; clock.beat(); live.tick()
run=live._run; ok(len(run.states)<=live.KEPT*24*1.2+70 and run.base>0 and clock.frame(S)>90,f'keeps {len(run.states)} frames from {run.base}, at {clock.frame(S)}')
ok(np.array_equal(run.tables('ELECTRIC')[0],np.array(run.records['ELECTRIC']['table'])),'table after old frames went'); live.KEPT=k
# slow motion, and a file
scene(2); settle(); clock.start(); clock._now['last']-=.1; clock.beat(); clock.stop(); f=clock.frame(S); bpy.ops.flow_sim.slow(); clock.start(); end=time.time()+20
while time.time()<end and not(live._run.slow and live._run.slow.done): live.tick()
ok(net.slow and live._run.slow.ready,f'slow motion gets ready at {f}'); seen=set()
for _ in range(20): clock._now['last']-=.1; clock.beat(); seen.add(live._run.slow.step())
ok(len(seen)>8 and clock.frame(S)>f+30 and live._spot(S)==f-1,f'and moves through its wave, {len(seen)} moments'); bpy.ops.flow_sim.slow(); ok(not net.slow and clock.frame(S)==f,'and goes back to its frame'); clock.stop()
bpy.ops.wm.save_as_mainfile(filepath=OUT+'/own.blend'); bpy.ops.wm.open_mainfile(filepath=OUT+'/own.blend'); C=bpy.context; S=C.scene; net=S.flow_net; C.view_layer.update(); settle()
ok(clock.frame(S)==1 and live._run.layers and len([o for o in S.objects if o.get('flow_empty')])==2,'a saved file opens and runs'); scene(*PICK); settle()
# calculate
net.frames=5; clock.stop(); bpy.ops.flow_sim.run(); ok(not clock.own(S) and net.electric_field and not net.electric_field.get('flow_empty'),'Calculate makes its result')
bpy.ops.flow_sim.clear(); net.live=True; settle()
# the picture
try:
    import gpu; gpu.init()
except Exception as err: print('no pictures here',err)
else:
    import mathutils
    off=gpu.types.GPUOffScreen(640,400); looks=[('ELECTRIC',k) for k in look.POWER_STYLES]+[('FLUID',k) for k in look.STYLES]
    for d,k in looks[:1]+looks[10:11]: pass
    def shoot(at,to,wide=640):
        eye=mathutils.Vector(at); way=(mathutils.Vector(to)-eye).normalized(); q=way.to_track_quat('-Z','Y'); back=mathutils.Matrix.LocRotScale(eye,q,None)
        f=1.6; n,z=.05,200; proj=mathutils.Matrix(((f*400/640,0,0,0),(0,f,0,0),(0,0,-(z+n)/(z-n),-2*z*n/(z-n)),(0,0,-1,0)))
        r,u=(back.col[i].to_3d() for i in(0,1))
        with off.bind():
            fb=gpu.state.active_framebuffer_get(); fb.clear(color=(.1,.1,.1,1),depth=1.0)
            view.paint(live._run.layers.values(),net,proj@back.inverted(),(*eye,1.0),r,u,1.3,.5)
            return np.array(fb.read_color(0,0,640,400,4,0,'FLOAT').to_list(),'f').reshape(400,640,4)
    for d,k in looks:
        at=live._run.points[d].place; who=live._run.points[d].owner; cut=at[:,0]<4 if d=='ELECTRIC' else at[:,0]>-99; at=at[cut]; mid=(at.min(0)+at.max(0))/2; far=np.ptp(at,axis=0).max()
        look.assign(net.look if d=='FLUID' else net.power_look,look.READY[d][k]); live._show(S,True); im=shoot(mid+np.array((.5,-1,.7))*far*.9,mid); part=(np.abs(im[...,:3]-.1).max(-1)>.02).mean()
        ok(part>.004 and np.isfinite(im).all(),f'{d} {k}: covers {100*part:.1f} %')
        if len(sys.argv)>3 or True: np.save(f'{OUT}/own_{d[0]}_{k.replace(" ","")}.npy',(im[::-1,:,:3].clip(0,1)*255).astype('u1'))
print('BAD',bad)
