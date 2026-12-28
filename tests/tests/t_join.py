exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
X=M.examples
def wipe():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
wipe(); net.connect='BOTH'
# a pin drives a relay in the network, whose contact feeds a pump that fills a tank watched by a sensor
def link(a,b,e='AUTO',f='AUTO'):
    l=a.flow_part.links.add(); l.target,l.end,l.target_end=b,e,f
def scene(coil=5,switch='RELAY'):
    wipe()
    g=X.box(C,'Gen','GENERATOR',(0,5,0),(1,1,1),volts=12,max_amps=60); r=X.box(C,'Switch',switch,(3,5,0),(1,1,1),**(dict(coil_volts=coil,coil_watts=.1) if switch=='RELAY' else {}))
    p=X.box(C,'Pump','PUMP',(6,5,0),(1,1,1),powered=True,volts=12,psi=20,max_gpm=20); low=X.box(C,'Low','TANK',(6,9,0),(3,3,3),fill=80); top=X.box(C,"High","TANK",(12,5,0),(.5,.5,.5),fill=20)
    link(g,r,'AUTO','IN'); link(r,p,'OUT','AUTO'); link(low,p,'AUTO','IN'); link(p,top,'OUT','AUTO')
    bb=A('BOARD',0,0); uno=A('CONTROLLER',0,-24,board='UNO',name='Uno'); pin={q.label:(q.x,q.y-24) for q in M.boards.BOARDS['UNO'].pins}
    t=A('TERMINAL',5,7,name='Lead'); t.flow_bench.out=r
    A('WIRE',*pin['7'],5,3,name='Pin Wire'); A('WIRE',*pin['5V'],1,1); A('WIRE',*pin['GND'],1,0)
    se=A('LEVEL',20,7,name='Level'); A('WIRE',20,5,20,1); A('WIRE',22,5,21,0); A('WIRE',21,5,*pin['A0'])
    se.flow_part.watch=top
    return g,r,p,low,top,uno,t,se,pin
g,r,p,low,top,uno,t,se,pin=scene(); C.view_layer.update()
ck('end is coil',M.leads.end_of(r)=='COIL'); ck('lead mesh reaches',max(v.co.length for v in t.data.vertices)>4,max(v.co.length for v in t.data.vertices))
row=K.rule(uno,'7',True); row.mode='HIGH'
def runs(sec=2,n=60): net.time_scale=1; return run(n)
sim=runs(); print(sim.notes)
ck('relay pulled',val(sim,'Switch','state')==1); ck('coil 5V',4.5<val(sim,'Switch','coil')<5.01,val(sim,'Switch','coil')); ck('pump on',val(sim,'Pump','across')>11)
F=lambda s,n,k,f=-1: float(s.record['FLUID']['table'][f][list(s.parts['FLUID']).index(n)][M.model.COLUMNS.index(k)])
ck('tank fills',F(sim,'High','fill')>F(sim,'High','fill',0),(F(sim,'High','fill',0),F(sim,'High','fill')))
ck('level seen',abs(sim.sees['Level'][0]-sim.parts['FLUID']['High'].volume/sim.parts['FLUID']['High'].capacity)<1e-9,sim.sees); a0=next(k for k in sim.parts['ELECTRIC'].values() if k.role=='MCU').seen.get('A0'); ck('A0 volts',abs(a0-(0.1+0.8*F(sim,'High','fill'))*val(sim,'Level','across'))<.03,(a0,val(sim,'Level','across')))
row.mode='LOW'; sim=runs(); ck('pump off',val(sim,'Pump','across')<.01 and val(sim,'Switch','state')==0)
# rule: pump runs until the tank is high enough
row.mode='RULE'; row.source='A0'; row.when='BELOW'; row.volts=.5+4*.25; top.flow_part.fill=24.5; net.time_scale=5; sim=run(120); s=[val(sim,'Switch','state',f) for f in range(120)]; ck('stops by itself',s[2]==1 and s[-1]==0,(s.index(0.0,3) if 0. in s[3:] else None,F(sim,'High','fill')))
st=sim.state(); two=M.model.Simulation(C); two.begin(); two.adopt(st); ck('state keeps view',two.sees['Level']==sim.sees['Level'])
net.time_scale=1
# PWM into a MOSFET of the network with a lamp behind it
wipe(); g=X.box(C,'Gen','GENERATOR',(0,5,0),(1,1,1),volts=12,max_amps=60); q=X.box(C,'Fet','TRANSISTOR',(3,5,0),(1,1,1),transistor_type='MOSFET'); la=X.box(C,'Lamp','LOAD',(6,5,0),(1,1,1),volts=12,watts=12); link(g,q,'AUTO','IN'); link(q,la,'OUT')
bb=A('BOARD',0,0); uno=A('CONTROLLER',0,-24,board='UNO',name='Uno'); t=A('TERMINAL',5,7,name='Lead'); t.flow_bench.out=q; A('WIRE',*pin['9'],5,3)
row=K.rule(uno,'9',True); row.mode='PWM'
for d in (25,50,90):
    row.duty=d; sim=run(2); ck(f'pwm lamp {d}',abs(val(sim,'Lamp','watts')-12*d/100)<.15,(val(sim,'Lamp','watts'),sim.took))
mo=X.box(C,'Motor','MOTOR',(6,8,0),(1,1,1),volts=12,watts=20,spin_up=.2); link(q,mo,'OUT'); 
for d in (30,80):
    row.duty=d; sim=run(60); ck(f'pwm motor {d}',0<val(sim,'Motor','fill')<=1.05 and abs(val(sim,'Motor','across'))<12.5,(val(sim,'Motor','fill'),val(sim,'Motor','across'),val(sim,'Motor','flow'),sim.took,sim.unsettled))
# scope over that
out=M.scope.trace(sim,2,.01); ck('scope runs',M.np.isfinite(out[0]).all() if hasattr(M,'np') else np.isfinite(out[0]).all(),(out[0].shape,float(abs(out[0]).max())))
# lead moves with its part
C.view_layer.update(); q.location.x+=4; C.view_layer.update(); M.leads.follow(S); far=t.matrix_world.inverted()@q.matrix_world.translation; d=min((v.co-far).length for v in t.data.vertices); ck('follows',d<1.0,d)
# the relay side of the bench with mains outside is not shorted
wipe(); g=X.box(C,'Gen','GENERATOR',(0,5,0),(1,1,1),volts=12); la=X.box(C,'Lamp','LOAD',(6,5,0),(1,1,1),volts=12,watts=12); bb=A('BOARD',0,0); re=A('RELAY',10,7,name='Relay'); sup=A('SUPPLY',-10,16); A('WIRE',-10,16,10,5); A('WIRE',-8,16,10,12); a=A('TERMINAL',15,5,name='La'); a.flow_bench.out=g; b=A('TERMINAL',15,12,name='Lb'); b.flow_bench.out=la
sim=run(3); ck('relay feeds lamp',abs(val(sim,'Lamp','watts')-12)<.6 and val(sim,'Relay','state')==1,(val(sim,'Lamp','watts'),val(sim,'Gen','flow'),sim.notes))
sup.flow_part.volts=0; sim=run(3); ck('relay off',val(sim,'Lamp','watts')<.01 and val(sim,'Gen','flow')<.01,val(sim,'Gen','flow'))
# live
net.live=True; L=M.live; 
print('BAD',bad)
