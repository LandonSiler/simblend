import sys,bpy,importlib,math,numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; mo=M.model; C=bpy.context; net=C.scene.flow_net; bad=0
def ck(n,got,want,tol=.01):
    global bad
    ok=abs(got-want)<=tol*max(abs(want),1e-9); bad+=not ok; print('  ok ' if ok else '  FAIL',n,f'got {got:.6g} want {want:.6g}')
def clear():
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; C.scene.frame_set(1); M.clear(C); net.scope.traces.clear(); net.time_scale=1; net.frames=30; net.substeps=1; net.connect='TOUCH'
def base(load=None,**g):
    clear(); X.box(C,'G','GENERATOR',(0,0,.5),(1,.8,.9),**{'volts':120,'max_amps':20,**g}); X.tube(C,'K','CABLE',[(.45,0,.5),(2.5,0,.5)],.03)
    if load: X.model(C,'L','LAMP',(2.65,0,.5),(.4,.4,.55),**load)
    C.view_layer.update(); M.nodes.ensure(C.scene); M.nodes.refresh(C.scene,True); C.view_layer.objects.active=bpy.data.objects['K']
def go(t):
    C.view_layer.update(); s=M.run(C); print('==',t,[o.name for o in mo.parts_in(C.scene)]); [print('   ',*r) for r in M.check.rows(net)]; print('   unsettled',s.unsettled); return s
def row(s,n,f=-1): return dict(zip(mo.COLUMNS,s.record['ELECTRIC']['table'][f][list(s.parts['ELECTRIC']).index(n)]))
def joints(s): print('   ',sorted({(a.obj.name,b.obj.name) for a,_i,b,_j in s.joints['ELECTRIC']}))
def ripple(n):
    d,i=M.scope._close_up(net.electric_field); return np.ptp(d[:-1,list(net.electric_field['flow_part_names']).index(n),0])
for me in ('RC','LC','R'):
    base(); print(bpy.ops.flow_sim.step_down(target=50,amps=2,method=me,ripple=.2)); s=go('free '+me); joints(s); ck('V',row(s,'Load')['pot'],50,.012); ck('W',row(s,'Load')['watts'],100,.025)
    if me!='R': print('  table ripple',row(s,'Filter Capacitor')['ripple']); ck('ripple<=limit',max(ripple('Filter Capacitor'),.2),.2,.03)
    bad+=len(M.check.rows(net))>0; print(M.stepdown.report(me,120,50,2,20,.2))
    base(dict(volts=50,watts=100)); 
    if me=='RC': C.view_layer.objects.active=bpy.data.objects['L']
    print(bpy.ops.flow_sim.step_down(method=me)); s=go('load '+me); joints(s); ck('V',row(s,'L')['pot'],50,.012); bad+=len(M.check.rows(net))>0
    print('   nodes',len(net.tree.nodes),'links',len(net.tree.links))
# links only
base(); net.connect='LINKS'; o=bpy.data.objects['K']; o.flow_part.links.add().target=bpy.data.objects['G']; M.nodes.refresh(C.scene,True); bpy.ops.flow_sim.step_down(target=50,amps=2,method='LC'); s=go('links'); joints(s); ck('V',row(s,'Load')['pot'],50,.012)
# from the source itself, high power, 12 V, AC
base(); C.view_layer.objects.active=bpy.data.objects['G']; bpy.ops.flow_sim.step_down(target=12,amps=15,method='LC'); s=go('from G'); print(row(s,'K')['pot'])
base(power_type='AC'); 
try: bpy.ops.flow_sim.step_down(target=50,amps=1,method='RC')
except Exception as e: print(e)
bpy.ops.flow_sim.step_down(target=50,amps=1,method='R'); s=go('AC R'); ck('V',row(s,'Load')['pot'],50,.012)
for a in ((50,120),(50,50)):
    try: M.stepdown.design('RC',*a,1); bad+=1
    except ValueError as e: print(e)
# solar example: the motor
clear(); X.BUILD['SOLAR POWER'](C); C.view_layer.update(); M.nodes.refresh(C.scene,True); C.view_layer.objects.active=bpy.data.objects['Motor']; print(bpy.ops.flow_sim.step_down(target=9,method='LC')); s=go('solar motor'); joints(s); print(row(s,'Motor',29))
print('BAD',bad)
