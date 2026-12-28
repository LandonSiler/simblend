import faulthandler; faulthandler.enable()
exec(open('/tmp/t/t_api.py').read().split("\n")[0])
import json,os,time,numpy as np
A=bpy.types.WindowManager.flow_api; import importlib; L=importlib.import_module('bl_ext.user_default.flow_sim.modules'); print(L.folder())
for f in os.listdir(L.folder()): os.remove(os.path.join(L.folder(),f))
def wipe():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
def boom(f,*a,**k):
    try: f(*a,**k)
    except (L.ModuleError,A.SpecError) as e: return str(e)
wipe(); M.bench_plans.build(S,'KEEPER'); C.view_layer.update(); a=A.read()
t=time.time(); k=L.save({'name':'My Keeper','line':'x','about':'Keeps','notes':'n'}); print(k,time.time()-t,[(f,os.path.getsize(L.folder()+'/'+f)) for f in os.listdir(L.folder())])
m=L.get(k); print(L.kinds(m),L.contents(m),L.facts(m)); sh=L.shape(k); print([x.shape for x in sh]); ck('shape',sh is not None)
n0=len(S.objects); t=time.time(); made=L.add(k); print(time.time()-t,sorted(o.name for o in made.values())); C.view_layer.update(); print(A.validate(A.read(),clear=True)); r=A.simulate(100); print(r['parts']['High Tank']['full'],r['parts']['High Tank 2']['full'],r['findings']); ck('both run',abs(r['parts']['High Tank']['full']['last']-r['parts']['High Tank 2']['full']['last'])<2)
wipe(); made=L.add(k); C.view_layer.update(); b=A.read(); ck('same conn',sorted(str(sorted(x)) for x in b['connections'])==sorted(str(sorted(x)) for x in a['connections'])); r=A.simulate(100); print(r['findings'])
# subset
wipe(); M.bench_plans.build(S,'BUTTON'); C.view_layer.update(); ob=[o for o in S.objects if o.name in ('LED','Resistor','Arduino Uno R3')]; print(ob); k2=L.save({'name':'Just LED'},objs=ob); c=L.get(k2)['circuit']; print(c); wipe(); L.add(k2); r=A.simulate(3); print(r['parts'].keys(),r['findings'])
# own mesh
wipe(); bpy.ops.mesh.primitive_uv_sphere_add(radius=.5,location=(1,2,3)); o=C.object; o.scale=(1,2,1); o.rotation_euler=(.3,0,.5); o.flow_part.role='TANK'; o.name='Ball'; mt=bpy.data.materials.new('r'); mt.diffuse_color=(1,0,0,1); 
if bpy.app.version<(5,0,0): mt.use_nodes=True
mt.node_tree.nodes['Principled BSDF'].inputs[0].default_value=(1,.1,0,1); o.data.materials.append(mt); C.view_layer.update()
w=[tuple(o.matrix_world@v.co) for v in o.data.vertices]; k3=L.save({'name':'Ball'}); L.add(k3); C.view_layer.update(); o2=S.objects['Ball 2']; w2=np.array([tuple(o2.matrix_world@v.co) for v in o2.data.vertices]); d=w2-np.array(w); print(d.ptp(0) if hasattr(d,'ptp') else np.ptp(d,axis=0), o2.data.materials[0].name); ck('mesh',np.ptp(d,axis=0).max()<1e-4)
ck('bad',boom(L.get,'OWN:../x.json') and boom(L.save,{'name':''}) and boom(L.delete,'READY:x.json')); L.rewrite(k3,{'name':'Ball B','about':'z'}); ck('rewrite',L.get(k3)['name']=='Ball B' and L.shape(k3) is not None)
L.give_out(k,'/tmp/t/share.json'); L.delete(k); os.path.exists; k4=L.take_in('/tmp/t/share.json'); ck('take',L.shape(k4) is None); n=len(bpy.data.objects); ns=len(bpy.data.scenes); t=time.time(); L.make_shape(k4); print('make',time.time()-t); ck('made shape',L.shape(k4) is not None and len(bpy.data.objects)==n and len(bpy.data.scenes)==ns and C.scene==S,(n,len(bpy.data.objects)))
ck("shape like",np.abs(np.ptp(L.shape(k4)[0],axis=0)-np.ptp(sh[0],axis=0)).max()<.02)
open(L.folder()+'/junk.json','w').write('{"a":1}'); print(len(L.listed()),L.broken()); json.dump(a,open('/tmp/t/plain.json','w')); print(L.take_in('/tmp/t/plain.json'))
print('BAD',bad)
