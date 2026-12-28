import sys,bpy,importlib
import numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; C=bpy.context; S=C.scene; net=S.flow_net; bad=0
def new(t=48):
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; S.frame_set(1); M.clear(C); net.tree=None; net.time_scale=1; net.frames=t; net.substeps=1; net.live=False
w=lambda n,a,b,y=0,**k: X.tube(C,n,'CABLE',[(a,y,0),(b,y,0)],.05,**{'diameter':4,**k})
def run():
    C.view_layer.update(); M.nodes.ensure(S); sim=M.model.Simulation(C); sim.run(lambda x:0); return sim
def tab(sim,n,k):
    t=sim.record['ELECTRIC']['table']; return np.array(t)[:,list(sim.parts['ELECTRIC']).index(n),M.model.COLUMNS.index(k)]
def ck(t,v,want,tol=.03):
    global bad; ok=abs(v-want)<=tol*max(abs(want),1e-3); bad+=not ok; print('ok  ' if ok else 'BAD ',t,round(float(v),4),want)
box=lambda n,r,x,y=0,**k: X.model(C,n,{'GENERATOR':'GENERATOR'}.get(r,r),(x,y,0),X._size(r,.6),**k)
# sensor into a voltmeter-ish load: signal volts
for t,prop,v,want in (('TEMPERATURE','degrees',77,.75),('MOTION','motion',True,3.3),('MOISTURE','moisture',50,2.0),('DISTANCE','inches',8,(27.86/20.32)**(1/1.15)),('LIGHT','lux',10,1.2)):
    new(); X.box(C,'G','GENERATOR',(0,0,0),(1,1,1),volts=5,max_amps=5); w('W',.45,1.05)
    made=X._row(C,0,0,1.0,[('S','SENSOR',.5,{'sensor_type':t,prop:v}),('Out',.8,dict(diameter=1)),('R','RESISTOR',.5,dict(resistance=1e6))])
    s=run(); ck(t,tab(s,'S','pot')[-1],want); print('   ',s.notes)
# potentiometer 25 pct into nothing: volts
new(); X.box(C,'G','GENERATOR',(0,0,0),(1,1,1),volts=10,max_amps=5); X._row(C,0,0,.45,[('W',.6,{}),('P','POTENTIOMETER',.5,dict(resistance=1e4,position=25)),('Out',.6,{}),('R','RESISTOR',.5,dict(resistance=1e7))]); s=run(); ck('dial 25%',tab(s,'P','pot')[-1],2.5); print(s.notes)
# buzzer
new(); X.box(C,'G','GENERATOR',(0,0,0),(1,1,1),volts=5,max_amps=5); X._row(C,0,0,.45,[('W',.6,{}),('B','BUZZER',.5,dict(volts=5,watts=.15))]); s=run(); ck('buzzer amps',tab(s,'B','flow')[-1],.03); print(s.notes)
b,_=M.examples.BUILD['MOTION LIGHT'],0
new(120); objs=b(C); s=run(); print(s.notes); names=list(s.parts['ELECTRIC']); 
for n in names:
    p=s.parts['ELECTRIC'][n]
    if p.role in('SENSOR','TRANSISTOR','LAMP','LED','LOAD','RESISTOR','BUZZER'): print(n,p.role,'pot',tab(s,n,'pot')[::24].round(2),'flow',tab(s,n,'flow')[::24].round(3),'warm',tab(s,n,'warmth')[-1].round(0))
print('BAD',bad)
