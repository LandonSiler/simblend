import sys,bpy,importlib
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; C=bpy.context; net=C.scene.flow_net; bad=0
def clear():
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; C.scene.frame_set(1); M.clear(C); net.time_scale=1; net.frames=48; net.substeps=1
def show(t):
    C.view_layer.update(); M.run(C); r=M.check.rows(net); print('==',t); [print('   ',*x) for x in r]; return r
for k in X.BUILD:
    clear(); net.frames=250 if k!='CHEMICALS' else 20; bpy.ops.flow_sim.example(kind=k) if 0 else X.BUILD[k](C); show(k)
def want(t,name,serious):
    global bad
    r=show(t); hit=[x for x in r if x[1]==name]
    ok=(max([x[0] for x in hit],default=None) if hit else None)==serious; bad+=not ok; print('   ok' if ok else '   FAIL',name,serious)
w=lambda n,a,b,**k: X.tube(C,n,'CABLE',[(a,0,0),(b,0,0)],.05,**k)
def pair(gen,last,load,wire={'diameter':4}):
    clear(); X.box(C,'G','GENERATOR',(0,0,0),(1,1,1),**{'volts':120,'max_amps':100,**gen}); w('W',.5,2.5,**wire); X.box(C,'L',last,(3,0,0),(1,1,1),**load)
pair({},'LOAD',dict(volts=120,watts=100)); want('fine','L',None); want('fine','W',None)
pair({},'LOAD',dict(volts=50,watts=100)); want('over','L',True)
pair({'volts':135},'LOAD',dict(volts=120,watts=100)); want('bit over','L',False)
pair({'volts':90},'LOAD',dict(volts=120,watts=100)); want('under','L',False)
pair({},'LOAD',dict(volts=120,watts=1500),{'diameter':1}); want('thin wire','W',False)
pair({},'LOAD',dict(volts=120,watts=3000),{'diameter':1}); want('very thin wire','W',True)
pair({'max_amps':5},'LOAD',dict(volts=120,watts=3000)); want('overload','G',False)
pair({'power_type':'AC'},'CAPACITOR',dict(rated_volts=500)); want('ac on cap','L',True)
pair({},'CAPACITOR',dict(rated_volts=100)); want('cap volts','L',True)
pair({'volts':12},'LED',{}); want('led','L',True)
pair({},'BATTERY',dict(volts=48,fill=50)); want('batt','L',True)
pair({},'RESISTOR',dict(resistance=.5)); want('res','L',None)
pair({'volts':8},'BATTERY',dict(volts=12,fill=0)); show('flat')
print('BAD',bad)
