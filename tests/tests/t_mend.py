import sys,bpy,importlib,math,numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; mo=M.model; C=bpy.context; S=C.scene; net=S.flow_net; bad=0
def ck(n,ok,x=''):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,x)
def clear():
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; S.frame_set(1); M.clear(C); net.scope.traces.clear(); net.time_scale=1; net.frames=20; net.connect='BOTH'; M.mend._known.clear()
def upd(): M.anchor.capture(S); C.view_layer.update(); M.nodes.refresh(S,True)
def wires(): return {frozenset((a.node.part.name,b.node.part.name)) for _l,a,b in M.nodes._wires(net.tree)}
def joints(): return {frozenset((a.obj.name,b.obj.name)) for js in mo.Simulation(C).joints.values() for a,_i,b,_j in js}
def kill(*n):
    for x in n: S.collection.objects.unlink(bpy.data.objects[x])
    upd()
def has(tag,*pairs):
    w,j=wires(),joints()
    for p in pairs: ck(f'{tag} {p}',frozenset(p) in w and frozenset(p) in j)
    ck(tag+' same',w==j,w^j)
w=dict(diameter=4)
def row(*p):
    clear(); r=X._row(C,.45,0,0,list(p)); C.view_layer.update(); M.nodes.ensure(S); upd(); return r
base=lambda:row(('G','GENERATOR',.8,dict(volts=12,max_amps=20)),('K1',1.0,w),('R','RESISTOR',.6,dict(resistance=5)),('K2',.8,w),('F','FUSE',.4,{}),('K3',.8,w),('L','LAMP',.6,dict(volts=12,watts=10)))
base(); has('start',('G','K1'),('K1','R'),('K2','F'),('K3','L'))
kill('R'); has('resistor',('K1','K2'),('K2','F'))
kill('F'); has('then fuse',('K1','K2'),('K2','K3'),('K3','L')); s=M.run(C); print(net.warnings); ck('lamp on',M.readout(C,bpy.data.objects['L'])[1]!='0 A',M.readout(C,bpy.data.objects['L']))
base(); kill('R','K2','F'); has('three at once',('K1','K3'))
base(); kill('R','F'); has('two',('K1','K2'),('K2','K3'))
base(); kill('K2'); ck('cable alone leaves a gap',not any('R' in p and 'F' in p for p in wires()) and len(wires())==4,wires())
base(); kill('L'); ck('end part',len(wires())==5,wires())
base(); kill('G'); ck('source',len(wires())==5,wires())
base(); net.mend=False; upd(); kill('R'); ck('switched off',frozenset(('K1','K2')) not in wires()); net.mend=True
base(); upd(); t=net.tree; M.nodes.pull(S); nd=M.nodes.part_nodes(t)[bpy.data.objects['R']]; t.nodes.remove(nd); bpy.data.objects['R'].flow_part.role='NONE'; upd(); has('node deleted',('K1','K2'))
# renamed is not deleted
base(); bpy.data.objects['R'].name='Q'; upd(); ck('renamed',frozenset(('K1','Q')) in wires() and len(wires())==6)
# part right at a machine, without a second cable
row(('G','GENERATOR',.8,dict(volts=12,max_amps=20)),('K1',1.0,w),('R','RESISTOR',.6,dict(resistance=5)),('K2',.8,w),('F','FUSE',.4,{}),('K3',.8,w),('L','LAMP',.6,{}))
# three cables at one switch
base(); y=X.tube(C,'K4','CABLE',[(bpy.data.objects['K2'].matrix_world.translation.x*0+float(M.anchor._ends(bpy.data.objects['K1'])[1][0])+.62,-1,.45),(float(M.anchor._ends(bpy.data.objects['K1'])[1][0])+.62,0,.45)],.03,**w); upd(); print(wires()); kill('R'); has('branch',('K1','K2'))
# water
clear(); X.BUILD['WATER'](C); upd(); print(wires()); n0=wires(); p=[o.name for o in mo.parts_in(S) if o.flow_part.role in('VALVE','PUMP')]; print(p); kill(p[0]); w1,j1=wires(),joints(); ck('water same',w1==j1,w1^j1); ck('water one way',len(w1)==len(n0)-2,(len(w1),len(n0)))
# examples: delete every inner part, one at a time: nothing breaks, wires equal joints
for ex in ('SOLAR POWER','STEP DOWN','MOTION LIGHT','AC BACKUP'):
    clear(); X.BUILD[ex](C); upd(); names=[o.name for o in mo.parts_in(S) if o.flow_part.role in mo.TWO_SIDED]
    for n in names:
        clear(); X.BUILD[ex](C); upd(); a=len(wires()); kill(n); w1,j1=wires(),joints(); ck(f'{ex} {n}',w1==j1,(a,len(w1),w1^j1))
# step down with things that can't move, and from the generator
for how in ('free','held','source'):
    row(('G','GENERATOR',.8,dict(volts=120,max_amps=20)),('K',1.6,w),('L','LAMP',.6,dict(volts=50,watts=100)))
    l=bpy.data.objects['L']; k=bpy.data.objects['K']
    if how=='held': l.keyframe_insert('location',frame=1); l.keyframe_insert('location',frame=9)
    at=l.location.copy(); print(bpy.ops.flow_sim.step_down(part='G' if how=='source' else 'K',source=120,target=50,method='LC')); upd(); w1,j1=wires(),joints(); ck(how+' same',w1==j1,w1^j1); s=M.run(C); print('  moved',(l.location-at)[:],net.warnings)
    v=float(M.readout(C,l)[0].split()[0]); ck(how+' 50 V',abs(v-50)<1,v)
    e=M.anchor._ends(k); d=max(np.linalg.norm(x-np.array(l.location)) for x in e[1:]); print('  cable end to lamp',d,'length',np.linalg.norm(e[1]-e[0]))

# panel rating
clear(); p=X.model(C,'P','SOLAR',(0,0,.5),(1,.05,1)) if 'SOLAR' in M.models.MODELS else X.box(C,'P','SOLAR',(0,0,.5),(1,1,.05)); X.tube(C,'K','CABLE',[(0,0,.5),(2,0,.5)],.03); X.model(C,'L','LAMP',(2.1,0,.5),(.4,.4,.55),volts=36,watts=4000); C.view_layer.update(); f=p.flow_part; f.sunlight=100
def watts():
    s=M.run(C); return max(s.record['ELECTRIC']['table'][-1][:,mo.COLUMNS.index('watts')])
a=watts(); full=f.panel_most; print(full,f.measured,f.panel_watts,a); ck('starts at the most',abs(f.panel_watts-full)<.01 and f.max_watts==0)
f.panel_watts=full/2; b=watts(); ck('half',abs(f.panel_watts-full/2)<.01 and b<.6*a,(a,b)); f.sunlight=50; c=watts(); f.sunlight=100; ck('light scales it',c<.6*b,(b,c))
f.panel_watts=full*3; ck('held to the most',abs(f.panel_watts-full)<.01 and f.max_watts==0,f.panel_watts); f.panel_watts=.8*full; p.scale=(.5,.5,.5); C.view_layer.update(); watts(); ck('smaller panel',abs(f.panel_watts-f.panel_most)<1e-3 and f.panel_most<.3*full,(f.panel_watts,f.panel_most)); p.scale=(1,1,1); C.view_layer.update(); watts(); ck('rating is back',abs(f.panel_watts-.8*full)<.1,f.panel_watts); f.unrealistic=True; f.panel_watts=full*3; ck('unrealistic',abs(f.panel_watts-3*full)<.1); f.panel_watts=0; ck('zero',f.panel_watts<.01)
print('BAD',bad)
