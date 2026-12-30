exec(open('/tmp/t/t_bed.py').read().split('# a board on the ground')[0])
import json,os
T=importlib.import_module('bl_ext.user_default.flow_sim.theory'); m=importlib.import_module('bl_ext.user_default.flow_sim.masses'); P=importlib.import_module('bl_ext.user_default.flow_sim.theory_page'); sl=S.flow_loads
near=lambda a,b,t=.01: abs(a/b-1)<t
if os.path.exists(L._shelf_file()): os.remove(L._shelf_file())
# data
for k,p in T.PLASTICS.items():
    for w,(name,_a,rows) in enumerate(p.ways):
        ok(f'{k} {name}',set(rows)==set(T.NAMES) and rows['PULL'] and rows['STIFF'] and all(r is None or 0<r[0]<=r[1] and r[2] for r in rows.values()))
        a=T.stuff(k,w); ok('weak below strong',a.pull<=a.other.pull and a.e<=a.other.e and a.weak and a.bend<=a.other.bend and a.push<=a.other.push)
    ok('sources',all(u.startswith('https://') for _t,u in p.sources))
# a bar on two supports with its weight in the middle, against 3 F L / 2 b d2 and F L3 / 48 E I
def bench(kg,mat='PLA',L_=.2,b_=.02,d=.01):
    clear()
    for x in (-L_/2,L_/2): box('S',(x,0,.05),(.002,.03,.1),'SUPPORT')
    o=box('Bar',(0,0,.1+d/2),(L_+.002,b_,d),'BEAM',mat=mat); o.flow_load.pinned=True; box('W',(0,0,.1+d+.01),(.002,.02,.02),'WEIGHT',kg); return o
o=bench(5); b=run(); p=get(b,'Bar'); own=p.weight*G*.2/8; M=5*G*.2/4+own; s=6*M/(.02*.01**2); weak,strong=L.ends(p)
print(p.free,p.long,b.loose,b.notes,L.verdict(p,b)); ok('stress',near(float(p.stress_high.max()),s,.03),float(p.stress_high.max()),s); ok('weak',near(weak,s/42.5e6,.03),weak,s/42.5e6); ok('strong',near(strong,s/87e6,.03),strong,s/87e6)
sag=5*G*.2**3/(48*1.71e9*.02*.01**3/12); ok('sag',near(p.sag,sag,.06),p.sag,sag); ok('limit word',L.limit(p)=='breaking strength')
o.flow_load.grade='HIGH'; b=run(); p=get(b,'Bar'); ok('strong counts',near(p.use,strong,.02) and near(L.ends(p)[0],weak,.02),p.use); o.flow_load.grade='LOW'
o.flow_load.way=1; b=run(); p=get(b,'Bar'); ok('across is weaker',L.ends(p)[0]>1.9*weak,L.ends(p),L.verdict(p,b))
o.flow_load.way=0; bpy.data.objects['W'].flow_load.mass=70; b=run(); ok('breaks',L.verdict(get(b,'Bar'),b)[0]=='Breaks',L.verdict(get(b,'Bar'),b),L.advice(get(b,'Bar'),b)); bpy.data.objects['W'].flow_load.mass=45; b=run(); ok('depends',L.verdict(get(b,'Bar'),b)[0]=='Depends',L.ends(get(b,'Bar')))
bpy.data.objects['W'].flow_load.mass=11; b=run(); ok('creep',L.verdict(get(b,'Bar'),b)[0]=='Not for long',L.verdict(get(b,'Bar'),b)); bpy.data.objects['W'].flow_load.mass=1; b=run(); ok('holds',L.verdict(get(b,'Bar'),b)[0]=='Holds')
r=M_=L.result(S)['pieces']['Bar']; ok('api',r['theory'] and r['use_weak_print']>r['use_strong_print'],r); json.dumps(r)
# the user's tests
d=sl.draft; d.plastic='PLA'; d.kind='BEND'; d.wide,d.thick,d.long=.02,.01,.2; d.broke=20; d.load=5; d.sag=.002; f=L.found_in(d); ok('bend formula',near(f['BEND'],3*20*G*.2/(2*.02*.01**2),1e-4) and near(f['STIFF'],5*G*.2**3/(4*.02*.01**3*.002),1e-4),f)
before=T.ranges('PLA',0)['BEND']
def add(kg,sag=.002): d.broke=kg; d.load=5; d.sag=sag; return P.click(bpy.context,'TEST_ADD','',lambda t,bad=False: print('  said',t,bad))
add(12); r=T.ranges('PLA',0,L.tests(S))['BEND']; ok('one only widens',r['low']<=before['low'] and r['high']==before['high'] and not r['own'],r)
ok('cleared',d.broke==0 and not L.found_in(d)); n=len(sl.tests); P.click(bpy.context,'TEST_ADD','',lambda t,bad=False: ok('refused',bad,t)); ok('none added',len(sl.tests)==n)
add(12.6,.0021); add(11.7,.0019); r=T.ranges('PLA',0,L.tests(S))['BEND']; import statistics as st
x=[math.log(v) for v in r['values']]; h=4.303*st.stdev(x)*math.sqrt(4/3); ok('three decide',r['own'] and near(r['low'],math.exp(st.mean(x)-h),1e-4) and near(r['high'],math.exp(st.mean(x)+h),1e-4),r)
ok('not ready',not T.ready('PLA',0,L.tests(S))[0]); bpy.data.objects['W'].flow_load.mass=5; L.now['touched']=True; b=L.work(S); p=get(b,'Bar'); ok('result follows without force',near(p.stuff.bend,r['low'],1e-4),p.stuff.bend)
add(12.1); add(12.3); ok('ready',T.ready('PLA',0,L.tests(S))==(True,5,5),T.ready('PLA',0,L.tests(S)))
P.click(bpy.context,'PROVE',('PLA',0,True),print); b=L.work(S); p=get(b,'Bar'); ok('main list',sl.proved=='PLA:0' and p.stuff.name=='PLA, tested' and p.stuff.weak)
sc=bpy.data.scenes.new('Two'); ok('others see them',len(L.unused_tests(sc))==5 and len(P._waiting(sc))==5); L.take_tests(sc); ok('taken',len(sc.flow_loads.tests)==5 and sc.flow_loads.proved=='PLA:0' and not L.unused_tests(sc))
L.drop_test(S,0); ok('dropped',len(L.saved_tests()[0])==4 and len(sl.tests)==4); ok('two scenes',not L.unused_tests(S))
open(L._shelf_file(),'w').write('{broken'); ok('broken file',L.saved_tests()==([],[])); P.plans(S,True); os.remove(L._shelf_file())
for k in T.PLASTICS:
    d.plastic=k
    for w in (0,1,2):
        d.way=w
        for kd in ('BEND','PULL','PRESS','KNOWN'):
            d.kind=kd
            for me in (0,1): P.plans(S,bool(me))
# file round trip, copying, undo names, shelf
clear(); x,_s=L.make(bpy.context,'PRINT'); ok('printed bar',x.flow_load.material=='PLA' and near(max(x.dimensions),.2032)); y,_s=L.make(bpy.context,'TILE'); ok('printed plate',y.flow_load.material=='PLA'); y.flow_load.area=2000; b=run(); q=next(p for p in b.solid if p.kind=='PLATE'); ok('plate range',q.use_other<q.use,q.use,q.use_other,L.verdict(q,b))
y.flow_load.material='PLANT'; y.flow_load.way=2; path='/tmp/t/theory.blend'; name=y.name; bpy.ops.wm.save_as_mainfile(filepath=path); bpy.ops.wm.open_mainfile(filepath=path); z=bpy.data.objects[name].flow_load; ok('kept',z.material=='PLANT' and z.way==2 and len(bpy.context.scene.flow_loads.tests)==4)
# Johnson and Euler meet
a=T.stuff('PETG',0); lam=math.pi*math.sqrt(2*a.e/a.push); ok('columns meet',near(m.allowed_push(a,lam*.9999,1),m.allowed_push(a,lam*1.0001,1),.001) and near(m.allowed_push(a,lam,1),a.push/2,.001))
print('BAD',bad)
