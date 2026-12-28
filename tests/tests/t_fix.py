import sys,bpy,importlib,time
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; C=bpy.context; net=C.scene.flow_net; bad=0
def clear():
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; C.scene.frame_set(1); M.clear(C); net.tree=None; net.time_scale=1; net.frames=48; net.substeps=1; net.live=False; M.fix.forget()
w=lambda n,a,b,**k: X.tube(C,n,'CABLE',[(a,0,0),(b,0,0)],.05,**k)
def pair(gen,last,load,wire={'diameter':4},role='GENERATOR'):
    clear(); X.box(C,'G',role,(0,0,0),(1,1,1),**{'volts':120,**({'max_amps':100} if role=='GENERATOR' else {}),**gen}); w('W',.45,2.55,**wire); X.box(C,'L',last,(3,0,0),(1,1,1),**load)
def go(t,least=1,only=None):
    global bad
    C.view_layer.update(); M.nodes.ensure(C.scene); M.run(C); a=time.time(); f=M.fix.finish(C); rows=M.check.rows(net); print('==',t,'%.2fs'%(time.time()-a))
    for (s,n,x) in rows:
        good,tried,busy=M.fix.offers(n,x); print('  ',s,n,x,'\n      tried',tried,[g.label for g in good])
        ok=len(good)>=least; bad+=not ok
        if not ok: print('      FAIL too few')
    # really do each
    n=len(rows) and rows[0]
    if not n: print('   FAIL no finding'); bad+=1; return
    good=M.fix.offers(n[1],n[2])[0]
    return rows[0],good
import copy
def each(build,t,least=1):
    global bad
    build(); r=go(t,least)
    if not r: return
    (s,n,x),good=r
    for k in range(len(good)):
        build(); C.view_layer.update(); M.nodes.ensure(C.scene); M.run(C); M.fix.finish(C)
        lab=M.fix.offers(n,x)[0][k].label
        try: res=bpy.ops.flow_sim.fix(name=n,text=x,index=k)
        except RuntimeError as e: res=str(e)
        left=[y for y in M.check.rows(net)]; ok=not any(y[1]==n and M.fix.clean(y[2])==M.fix.clean(x) for y in left) and res=={'FINISHED'}; bad+=not ok
        print('     ','ok  ' if ok else 'FAIL',lab,left if left else '',res if not ok else '')
P=lambda *a,**k:(lambda: pair(*a,**k))
each(P({'volts':12},'LED',{}),'led 12V')
each(P({},'LOAD',dict(volts=50,watts=100)),'load over',2)
each(P({'volts':90},'LOAD',dict(volts=120,watts=100)),'load under')
each(P({},'LOAD',dict(volts=120,watts=1500),{'diameter':1}),'thin wire')
each(P({},'LOAD',dict(volts=120,watts=1500),{}),'thin') if 0 else None
each(P({'max_amps':5},'LOAD',dict(volts=120,watts=3000)),'overload')
each(P({'power_type':'AC'},'LED',{}),'ac led')
each(P({'power_type':'AC','volts':24},'MOTOR',dict(volts=30,watts=200)),'ac motor')
each(P({},'MOTOR',dict(volts=120,watts=200,motor_type='AC')),'dc on ac motor')
each(P({},'CAPACITOR',dict(rated_volts=100)),'cap')
each(P({'volts':58},'BATTERY',dict(volts=12,fill=20)),'battery',0)
each(P({},'RESISTOR',dict(resistance=.5)),'resistor',0)
each(P({'volts':12},'SENSOR',{}),'sensor')
each(P({'volts':12},'BUZZER',{}),'buzzer')
def fuse():
    clear(); X.box(C,'G','GENERATOR',(0,0,0),(1,1,1),volts=12,max_amps=100); w('W',.45,1.55,diameter=4); X.box(C,'F','FUSE',(2,0,0),(1,.4,.4),fuse_amps=5); net.frames=250; w('W2',2.45,3.55,diameter=4); X.box(C,'L','LOAD',(4,0,0),(1,1,1),volts=12,watts=100)
each(fuse,'fuse')
print('BAD',bad)
