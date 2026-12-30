import sys,bpy,importlib,numpy as np,time
for z in ('simblend-0.37.0.zip',): bpy.ops.extensions.package_install_files(filepath='/tmp/t/'+z,repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); C=bpy.context; S=C.scene; bad=0; net=S.flow_net; net.live=False
B,K=M.bench,M.bench_make
def ck(n,ok,x=''):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,x)
def clear():
    K.remove([o for o in bpy.data.objects if o.type=='MESH'])
def run(frames=2):
    C.view_layer.update(); sim=M.model.Simulation(C); sim.begin(); t=time.time()
    for f in range(frames): sim.step(f)
    sim.took=(time.time()-t)/frames
    return sim
def val(sim,name,key,f=-1):
    parts=list(sim.parts['ELECTRIC']); return float(sim.record['ELECTRIC']['table'][f][parts.index(name)][M.model.COLUMNS.index(key)])
A=lambda kind,*a,**k: K.add(S,kind,*a,**k)
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
# every kind makes a mesh
for k in B.KINDS: o=A(k,0,0); ck('mesh '+k,len(o.data.polygons)>4,len(o.data.polygons))
for b in M.boards.BOARDS: o=A('CONTROLLER',0,0,board=b); ck('mesh '+b,len(o.data.polygons)>50)
clear()
# 5 V supply, 220 ohm, red LED
bb=A('BOARD',0,0); sup=A('SUPPLY',-10,16)
A('WIRE',-10,16,1,17,name='W1'); A('WIRE',-8,16,1,16,name='W2')
A('WIRE',7,17,7,14,name='W3'); r=A('RESISTOR',7,13,11,13,name='R'); led=A('LED',11,12,12,12,name='LED'); A('WIRE',12,14,13,16,name='W4')
sim=run(); i=val(sim,'LED','flow'); ck('led current',abs(i-(5-1.8-.0)/(220+10+.3))<3e-4,i); ck('volts',abs(val(sim,'R','across')-i*220)<1e-3)
print(sim.notes, sim.took); ck('kirchhoff',abs(val(sim,'Bench Supply','flow')-i)<1e-5,val(sim,'Bench Supply','flow'))
for (p,leg,sp),row in zip(sim.legs(),sim.record['ELECTRIC']['pins'][-1]): print('   ',p.obj.name,leg,row.round(4))
# turned LED blocks
led.flow_bench.x,led.flow_bench.x2=12,11; sim=run(); ck('led wrong way',val(sim,'LED','flow')<1e-6,val(sim,'LED','flow'))
led.flow_bench.x,led.flow_bench.x2=11,12
# Uno drives LED on pin 13 through R
for o in ('Bench Supply','W1','W2','W3','W4'): K.remove([bpy.data.objects[o]])
uno=A('CONTROLLER',0,-24,board='UNO',name='Uno'); pins={p.label:(p.x,p.y-24) for p in M.boards.BOARDS['UNO'].pins}
A('WIRE',*pins['9'],7,14,name='W3'); A('WIRE',12,14,*pins['GND'],name='W4')
row=K.rule(uno,'9',True)
for mode,duty,goal in (('HIGH',50,1),('LOW',50,0),('PWM',30,.3),('PWM',5,.05),('INPUT',0,0)):
    row.mode=mode; row.duty=duty; sim=run(3); i=val(sim,'LED','flow'); on=(5-1.8)/(220+25+10)
    ck(f'uno {mode} {duty}',abs(i-goal*on)<4e-4*(goal+.1)*2+1e-5,(i,goal*on,sim.took))
row.mode='BLINK'; row.seconds=.5; row.duty=50; sim=run(24); s=[round(val(sim,'LED','flow',f)*1000,1) for f in range(24)]; ck('blink',s[0]>10 and s[7]<.1 and s[13]>10,s)
# knob steers
p=A('POT',20,13,name='Knob'); A('WIRE',20,14,*pins['5V'],name='P1'); A('WIRE',24,14,*pins['GND.2'],name='P2'); A('WIRE',22,14,*pins['A0'],name='P3')
row.mode='FOLLOW'; row.source='A0'
for pos in (0,25,80,100): p.flow_part.position=pos; sim=run(4); i=val(sim,'LED','flow'); ck(f'follow {pos}',abs(i-pos/100*on)<2e-4,(i,pos/100*on))
row.mode='RULE'; row.volts=2.5
for pos in (40,60): p.flow_part.position=pos; sim=run(4); i=val(sim,'LED','flow'); ck(f'rule {pos}',(i>.01)==(pos>50),i)
print(sim.parts['ELECTRIC']['Uno'].seen, val(sim,'Uno','pot'), val(sim,'Uno','flow'))
print(sim._check_ratings())

# motor through a MOSFET with PWM, against slow averages
clear(); bb=A('BOARD',0,0); uno=A('CONTROLLER',0,-24,board='UNO',name='Uno'); bat=A('FOURAA',-20,16,name='Bat')
A('WIRE',-20,16,1,17,name='W1'); A('WIRE',-18,16,1,16,name='W2'); A('MOTOR',-20,5,name='Mot'); A('MOSFET',10,6,name='Q')
A('WIRE',7,17,-20,5,name='W3'); A('WIRE',-17,5,11,5,name='W4'); A('WIRE',12,5,13,16,name='W5'); A('WIRE',*pins['9'],10,4,name='W6'); A('WIRE',*pins['GND'],14,16,name='W7')
A('DIODE',11,3,20,3,name='D'); A('WIRE',20,4,25,17,name='W8'); A('RESISTOR',10,3,12,3,name='Pull',resistance=10000)
row=K.rule(uno,'9',True)
for mode,duty in (('HIGH',100),('PWM',50),('PWM',10),('LOW',0)):
    row.mode=mode; row.duty=duty; sim=run(48); s=bpy.data.objects['Mot'].flow_part
    print(mode,duty,'speed',val(sim,'Mot','fill'),'amps',val(sim,'Mot','flow'),'q avg',sim.record['ELECTRIC']['q'][-1][sim.parts['ELECTRIC']['Mot'].main],'volts',val(sim,'Mot','across'),'ms',sim.took*1000,'unsettled',sim.unsettled,sim.notes)
# RC filter behind a PWM pin
clear(); bb=A('BOARD',0,0); uno=A('CONTROLLER',0,-24,board='UNO',name='Uno'); A('WIRE',*pins['9'],5,4,name='W1'); A('RESISTOR',5,3,9,3,name='R',resistance=1000); cap=A('CAPACITOR',9,4,11,4,name='Cap',microfarads=100); A('WIRE',11,3,*pins['GND'],name='W2')
row=K.rule(uno,'9',True); row.mode='PWM'; row.duty=40
sim=run(24); v=[val(sim,'Cap','across',f) for f in range(24)]; import math; ck('rc end',abs(v[-1]-2*(1-math.exp(-23/24/.1025)))<.05,v[-1]); ck('rc early',abs(v[3]-2*(1-math.exp(-3/24/.1025)))<.25,(v[3],2*(1-math.exp(-3/24/.1025)))); print('ms',sim.took*1000,'ripple',val(sim,'Cap','ripple'))
# LED with capacitor behind PWM: seek with a one way load
A('LED',9,5,12,5,name='LED'); A('WIRE',12,4,*pins['GND.2'],name='W3'); sim=run(24); print('led+cap',val(sim,'LED','flow'),val(sim,'Cap','across'),'ms',sim.took*1000,sim.unsettled)
# relay, button, pull-up, esp
clear(); bb=A('BOARD',0,0); esp=A('CONTROLLER',20,4,board='ESP32',name='Esp'); ep={p.label:(p.x+20,p.y+4) for p in M.boards.BOARDS['ESP32'].pins}; print(ep['D4'],ep['VIN'])
def beside(label,k=1): x,y=ep[label]; return (x, y-1 if y==4 else y+1)
A('BUTTON',5,7,name='Btn'); A('WIRE',5,6,*beside('D4'),name='W1'); A('WIRE',7,6,*beside('GND.2'),name='W2')
A('LED',50,5,51,5,name='LED'); A('RESISTOR',46,6,50,6,name='R',resistance=100); A('WIRE',46,5,*beside('D2'),name='W3'); A('WIRE',51,6,*beside('GND'),name='W4')
a=K.rule(esp,'D4',True); a.mode='PULLUP'; b=K.rule(esp,'D2',True); b.mode='RULE'; b.source='D4'; b.when='BELOW'; b.volts=1.0
sim=run(3); ck('not pressed',val(sim,'LED','flow')<1e-5,sim.parts['ELECTRIC']['Esp'].seen); bpy.data.objects['Btn'].flow_part.closed=True; sim=run(3); ck('pressed',abs(val(sim,'LED','flow')-(3.3-1.8)/135)<4e-4,val(sim,'LED','flow'))
esp.flow_bench.usb=False; sim=run(3); ck('no power',val(sim,'LED','flow')<1e-5 and sim.parts['ELECTRIC']['Esp'].alive==0)
print(sim._check_ratings())

# check and fixes
def found(sim): return sim._check_ratings()+sim.notes
clear(); bb=A('BOARD',0,0); uno=A('CONTROLLER',0,-24,board='UNO',name='Uno'); A('WIRE',*pins['9'],11,3,name='W1'); led=A('LED',11,4,12,4,name='LED'); A('WIRE',12,3,*pins['GND'],name='W2')
row=K.rule(uno,'9',True); row.mode='HIGH'; f=found(run()); print(f); ck('led and pin found',any('LED carries' in x for x in f) and any('pin 9 carries' in x for x in f))
row.mode='PWM'; row.duty=20; f=found(run()); print(f); ck('peak counts',any('pin 9 carries' in x for x in f))
row.mode='HIGH'; net.frames=24; net.live=False
import bl_ext.user_default.flow_sim as F
print(bpy.ops.flow_sim.run()); print(net.warnings); got=M.fix.finish(C)
for k,v in got.items(): print('  fix',k[0],k[1][:40],[x.label for x in v[0]],v[1])
key=next((k for k,v in got.items() if v[0]),None); ck('has a fix',key is not None)
if key:
    n=len(B.items(S)); print(bpy.ops.flow_sim.fix(name=key[0],text=key[1],index=0)); C.view_layer.update(); ck('added',len(B.items(S))==n+1); f=found(run()); ck('fixed',not f,f)
    for o in B.items(S): print('    ',o.name,[l[:2] for l in B.legs(o)] if o.name!='Uno' else '')
f=net.electric_field; pp=M.display.pins_of(f,5); ck('stored pins',len(pp)>6,{k:tuple(round(x,3) for x in v) for k,v in list(pp.items())[:4]})
row=K.rule(uno,'9',True); row.mode='PWM'; row.duty=30; bpy.ops.flow_sim.run(); f=net.electric_field; M.scope.capture(C,5); info=list(f['flow_scope_info']); tr=np.array(f['flow_scope'][:]).reshape(int(info[0]),-1,4); k=list(f['flow_part_names']).index('LED'); on=(tr[:,k,1]>.005).mean(); ck('scope pulses',abs(info[2]-490)<1 and abs(on-.3)<.02,(info,on))
row.mode='FOLLOW'; row.source='D7'; K.rule(uno,'A5',True); f=found(run()); print(f); ck('rule notes',any('needs another pin' in x for x in f))
A('BLOCK9V',-20,16,name='Bat'); A('WIRE',-20,16,*pins['A0'],name='B1'); A('WIRE',-18,16,*pins['GND.2'],name='B2'); f=found(run()); print(f); ck('9 V on a pin',any('A0 gets' in x for x in f))
print('BAD',bad)


