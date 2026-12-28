exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import json
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
A=bpy.types.WindowManager.flow_api; V=M.bench_view; L=M.live
class B1:
    timed=True
    def __init__(s,code): s.code,s.n,s.log,s.t=code,0,[],0
    def think(s,clock,read):
        if clock>s.t or not s.n: s.t=clock; s.n+=1; s.log.append((round(clock,2),read('A0')))
        if s.code=='boom' and clock>.5: raise RuntimeError('oops')
        return {'13':('OUT',float(int(clock*2)%2)),'2':('UP',0),'A0':('IN',0),'8':('OUT',.3)}
    def state(s): return s.n,s.t
    def adopt(s,st): s.n,s.t=st
    def off(s,c): s.n=0
    def findings(s): return [(False,'line 3 is odd')]
    def said(s): return 'hello'
    def close(s): s.closed=1
class Mk:
    label,text,languages='Test','Runs tests',('test',)
    codes={}
    def key(s,o): return s.codes[o.name]
    def make(s,o,b):
        if s.codes[o.name]=='bad': raise ValueError('no good')
        return B1(s.codes[o.name])
    def write(s,o,row): s.codes[o.name]=row['code']
    def read(s,o): return {'language':'test','code':s.codes[o.name]}
    def problems(s,row,board): return ['empty'] if not row['code'] else []
    def draw(s,l,c,o): pass
    def open(s,c,o): s.opened=o
mk=bpy.types.WindowManager.flow_brains['t']=Mk()
led={"breadboard":[{"kind":"UNO","name":"Uno","program":{"language":"test","code":"ok"}},{"kind":"RESISTOR","name":"R1","settings":{"resistance":220}},{"kind":"LED","name":"L1"}],
 "connections":[["Uno.13","R1.1"],["R1.2","L1.+"],["L1.-","Uno.GND"]]}
ck('empty',A.validate({"breadboard":[{"kind":"UNO","program":{"language":"test","code":""}}]})!=[])
A.build(led); r=A.simulate(2); print(r['parts']['L1'],r['findings'],r['serial']); ck('runs',r['parts']['L1']['amps']['max']>.01 and r['parts']['L1']['amps']['min']<1e-3); ck('note',any('line 3' in f['text'] for f in r['findings']))
a=A.read(); ck('program out',a['breadboard'][1]['program']['code']=='ok'); u=S.objects['Uno']
ck('enum',u.flow_bench.runs=='t'); u.flow_bench.runs='RULES'; ck('off',u.flow_bench.brain==''); u.flow_bench.runs='t'; ck('on',u.flow_bench.brain=='t')
net.live=True; S.frame_set(1); L.refresh(S); run_=L._run; run_.compute(60); S.frame_set(20); print(V.doing(u)); ck('doing',V.doing(u)['8']=='PWM 30%' and V.doing(u)['2']=='PULL UP'); w=[V.doing(u)['13'] for f in (5,20,30) if not S.frame_set(f)]; ck('word',w==['LOW','HIGH','LOW'],w)
s=run_.setup.numbers; mk.codes['Uno']='other'; ck('key counts',L.Setup(S).numbers!=s); pass
mk.codes['Uno']='boom'; r=A.simulate(2); print(r['findings']); ck('boom',any('oops' in f['text'] for f in r['findings']))
mk.codes['Uno']='bad'; r=A.simulate(1); print(r['findings']); ck('bad',any('no good' in f['text'] for f in r['findings']))
del bpy.types.WindowManager.flow_brains['t']; r=A.simulate(1); print(r['findings'],u.flow_bench.runs); ck('missing',any('extension that runs' in f['text'] for f in r['findings'])); V.doing(u)
import tempfile,os; p=tempfile.mktemp('.json'); bpy.types.WindowManager.flow_brains['t']=mk; mk.codes['Uno']='ok'; print(bpy.ops.flow_sim.save_plan(filepath=p),bpy.ops.flow_sim.load_plan(filepath=p,clear=True)); 
try: print(bpy.ops.flow_sim.load_plan(filepath=p))
except RuntimeError as e: print('refused',str(e)[:90])
print('BAD',bad)
