import sys,bpy,importlib,numpy as np,random,glob
for z in ('simblend-0.46.0.zip',): bpy.ops.extensions.package_install_files(filepath='/tmp/t/'+z,repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); C=bpy.context; bad=0
def ck(n,ok,x=''):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,x)
def col(o,k='flow_color'): a=np.empty(len(o.data.vertices)*4,np.float32); o.data.attributes[k].data.foreach_get('color',a); return a
for kind in ('CHEMICALS','WATER','aquaponics.EXAMPLE'):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    M.clear(C); bpy.ops.flow_sim.example(kind=kind); net=C.scene.flow_net
    seen=[]
    for mode in ('POTENTIAL','FLOW','LOSS','MIXTURE','CHEMICAL'):
        if net.chemicals: net.color_chemical=net.chemicals[0].name if kind=='CHEMICALS' else 'nitrate'
        net.fluid_color=mode; live=col(net.fluid_field).copy(); bpy.ops.flow_sim.run(); ck(f'{kind} {mode} live = calculated',np.abs(live-col(net.fluid_field)).max()<.02,(live.min(),live.max())); seen.append(live)
    ck('modes differ',len({x.tobytes() for x in seen})>=3)
net=C.scene.flow_net
for i,it in enumerate(M.styles.gallery()): net.look.gallery=it[0]; ck('pick '+it[0],net.look.style==it[0]and not M.look.differs(net.look,M.styles.every()[it[0]]))
net.look.waves=1.77; ck('changed',M.look.differs(net.look,M.styles.every()[net.look.style]))
for k in range(200):
    n,s=M.look.surprise(random.Random(k)); M.look.assign(net.look,s); assert not M.look.differs(net.look,s),(k,s)
bpy.ops.flow_sim.style(name='Lava'); print(bpy.ops.flow_sim.save_style(name='Zed')); ck('saved picture',M.styles.picture('Zed')=='Lava' and 'Zed' in [g[0] for g in M.styles.gallery()]); ck('gallery shows saved',net.look.gallery=='Zed')
bpy.ops.flow_sim.next_style(step=1); ck('next wraps',net.look.style=='Particles',net.look.style); bpy.ops.flow_sim.style(name='Zed'); bpy.ops.flow_sim.remove_style(); ck('removed',net.look.style=='Lava' and 'Zed' not in M.styles.every())
for f in []:
    bpy.ops.wm.open_mainfile(filepath=f); C=bpy.context; net=C.scene.flow_net; N=M.nodes; parts=M.model.parts_in(C.scene)
    try:
        t=N.ensure(C.scene); N.refresh(C.scene,True); a=(len(parts),len(t.nodes),len(M.model.touching(C.scene)),len(t.links))
        if net.fluid_field: net.fluid_color='FLOW'
        r=bpy.ops.flow_sim.run(); ck('old '+f[-35:],a[0]==a[1] and a[3]>=a[2]-0 and r=={'FINISHED'},a)
    except Exception as e: import traceback; traceback.print_exc(); ck('old '+f[-35:],False)
print('BAD',bad)
