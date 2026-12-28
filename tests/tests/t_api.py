exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import json,time
def wipe():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
wipe(); A=bpy.types.WindowManager.flow_api; SE=A.SpecError
def err(f,*a,**k):
    try: f(*a,**k)
    except SE as e: return e.problems
    return None
d=A.describe(); s=json.dumps(d); print(len(s), {k:len(json.dumps(v)) for k,v in d.items()}); json.dumps(A.describe('LEVEL')); print(A.describe('RELAY')['network']['RELAY']['settings'].keys())
led={"breadboard":[{"kind":"UNO","name":"Uno","pins":{"13":{"mode":"BLINK","seconds":1}}},{"kind":"RESISTOR","name":"R1","settings":{"resistance":220}},{"kind":"LED","name":"L1"}],
 "connections":[["Uno.13","R1.1"],["R1.2","L1.+"],["L1.-","Uno.GND"]]}
ck('valid',A.validate(led)==[],A.validate(led)); m=A.build(led); print(m)
r=A.simulate(3,series=['L1'],points=10); print(json.dumps(r)[:900]); ck('led blinks',r['parts']['L1']['amps']['max']>.005 and r['parts']['L1']['amps']['min']<1e-4); ck('clean',r['findings']==[],r['findings'])
back=A.read(); print(json.dumps(back)); 
n=len(S.objects); ck('same again invalid',A.validate(back)!=[]); m=A.build(back,clear=True); C.view_layer.update(); ck('same count',len(S.objects)==n,(n,len(S.objects))); ck('names',set(m)=={'Uno','R1','L1','Breadboard'},set(m)); b2=A.read(); ck('round trip',b2==back,b2)
ck('no leftovers',not [o for o in bpy.data.objects if o.name.startswith('~')])
r2=A.simulate(3); ck('same result',r2['parts']['L1']==r['parts']['L1'])
lo=A.read(layout=False); m=A.build(lo,clear=True); r3=A.simulate(3); ck('short round trip',r3['parts']['L1']['amps']==r['parts']['L1']['amps'],r3['parts'].get('L1'))
# problems
print(A.validate({"parts":[{"type":"BATERY"},{"type":"TANK","settings":{"fil":3,"fill":200},"size":-1}],"breadboard":[{"kind":"LED","name":"L1"},{"kind":"UNO","pins":{"99":"BLINK","9":{"mode":"BLNK"}},"program":{"language":"arduino","code":""}}],"connections":[["L1.x","R1.1"],["Nope","R1.1"],["R1","L1.+"]],"wat":1}))
print(A.validate([])); print(A.validate({"format":"x","version":9}))
# rollback: no room
n=A.read(); cnt=len(S.objects); e=err(A.build,{"breadboard":[{"kind":"LED","name":"L9","at":[0,2]}]}); print(e); ck('rollback',A.read()==n and len(S.objects)==cnt)
e=err(A.build,{"breadboard":[{"kind":"LED","name":"L9","at":[0,2]}]},clear=True); nn=A.read(); ck('rollback clear',nn==n and len(S.objects)==cnt,(cnt,len(S.objects)))
# resistor forgotten: fix
wipe(); bad_={**led,"breadboard":[led["breadboard"][0],led["breadboard"][2]],"connections":[["Uno.13","L1.+"],["L1.-","Uno.GND"]]}
A.build(bad_); f=A.examine(3); print(json.dumps(f)); k=[x for y in f for x in y.get('fixes',())]; ck('has fix',k!=[]); A.repair(k[0]['number']); f=A.examine(3); ck('repaired',f==[],f)
# whole keeper
wipe(); keep={"settings":{"time_scale":5},"parts":[
 {"name":"Low","type":"TANK","size":[1,1,.8],"location":[0,0,.4],"settings":{"fill":90}},
 {"name":"Pump","type":"PUMP","size":.4,"location":[1.5,0,.2],"settings":{"psi":12,"max_gpm":30,"volts":12}},
 {"name":"High","type":"TANK","size":[.5,.5,.5],"location":[3,0,1.5],"settings":{"fill":10}},
 {"name":"Bat","type":"BATTERY","settings":{"volts":12,"technology":"LFP","fill":90}},
 {"name":"Relay","type":"RELAY","settings":{"coil_volts":5,"coil_watts":.1,"rating":30}}],
 "breadboard":[{"name":"Uno","kind":"UNO","pins":{"7":{"mode":"RULE","source":"A0","when":"BELOW","volts":2.9}}},{"name":"Lvl","kind":"LEVEL","watch":"High"}],
 "connections":[["Low","Pump.IN"],["Pump.OUT","High"],["Bat","Relay.IN"],["Relay.OUT","Pump.POWER"],["Uno.7","Relay.COIL"],["Uno.5V","Lvl.+"],["Uno.GND","Lvl.-"],["Uno.A0","Lvl.Out"]]}
ck('keep valid',A.validate(keep)==[],A.validate(keep)); t=time.time(); m=A.build(keep); print(list(m),time.time()-t); t=time.time(); r=A.simulate(100,series=['High']); print(time.time()-t, r['findings'], r['series']['High']['full'][::6], r['parts']['Relay'])
ck('keeper',58<r['parts']['High']['full']['last']<66,r['parts']['High'])
a=A.read(); print(json.dumps(a)); A.build(a,clear=True); r2=A.simulate(100); ck('keeper round',abs(r2['parts']['High']['full']['last']-r['parts']['High']['full']['last'])<1.5,(r2['parts']['High'],r2['findings'])); ck('conn same',sorted(map(str,A.read()['connections']))==sorted(map(str,a['connections'])))
A.change('Bat',settings={'volts':12.5}); ck('change',S.objects['Bat'].flow_part.volts==12.5); print(err(A.change,'Bat',settings={'volts':'x'}),err(A.change,'Bot'),err(A.change,'Uno',pins={'3':'NO'}))
A.change('Uno',pins={'9':{'mode':'PWM','duty':30}}); A.disconnect('Uno.7','Relay.COIL'); r=A.simulate(20); ck('cut',r['parts']['Relay']['on']['max']==0); A.connect('Uno.7','Relay.COIL'); r=A.simulate(20); ck('joined',r['parts']['Relay']['on']['max']==1); print(err(A.disconnect,'Uno.7','Lvl.+'),err(A.connect,'High','Uno.7'),err(A.connect,'High','Bat'))
A.remove(['Lvl']); ck('gone','Lvl' not in S.objects); r=A.simulate(3000000); print(r['step'],r['findings'][:2])
print(err(A.simulate,-1),err(A.repair,5),err(A.simulate,3,series=['x']))
# every example and plan reads and comes back
for k in M.bench_plans.PLANS:
    wipe(); M.bench_plans.build(S,k); C.view_layer.update(); a=A.read(); p=A.validate(a,clear=True); ck('plan '+k,p==[],p); x=A.simulate(4); A.build(a,clear=True); y=A.simulate(4)
    dif={n:(x['parts'][n],y['parts'].get(n)) for n in x['parts'] if any(abs(v['last']-y['parts'].get(n,{}).get(w,{'last':9e9})['last'])>.03*abs(v['last'])+1e-3 for w,v in x['parts'][n].items())}
    ck('same '+k,not dif,str(dif)[:300])
print('BAD',bad)
