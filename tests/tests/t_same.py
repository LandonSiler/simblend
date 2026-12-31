"""Ready-made circuits: the code that a board shows is the code that it runs, and it does what the circuit promises."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import json,time,importlib
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
K=importlib.import_module('bl_ext.user_default.flow_sim.extensions.flow_controller'); X=importlib.import_module('bl_ext.user_default.flow_sim.extend'); A=bpy.types.WindowManager.flow_api; L=M.live; MO=M.modules; J=K.pinjobs
def wipe():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
def unos(): return [o for o in S.objects if o.type=='MESH' and o.flow_bench.kind=='CONTROLLER']
def mean(r,name,what='amps'): return r['parts'][name][what]['average'] if 'average' in r['parts'][name][what] else r['parts'][name][what]
bpy.ops.flow_controller.distrust()
def flat(r): return {(n,k,q):v for n,row in r['parts'].items() for k,x in row.items() if isinstance(x,dict) for q,v in x.items() if isinstance(v,(int,float)) and not isinstance(v,bool)}
def alike(tag,seconds,off=.06):
    """the same circuit by its program, and by its rules"""
    r=A.simulate(seconds); f=[x['text'] for x in r['findings']]; ck(tag+' no complaint',not any('program' in t or 'compiler' in t for t in f),f)
    for o in unos(): o.flow_bench.brain=''
    q=A.simulate(seconds)
    for o in unos(): o.flow_bench.brain=K.KEY
    a,b=flat(r),flat(q); top={}
    for (n,k,_q),v in b.items(): top[k]=max(top.get(k,0),abs(v))
    # the first moment, before a program starts, counts for the highest value only
    far=lambda n,k,q: abs(a.get((n,k,q),0)-b.get((n,k,q),0))>off*max(top[k],1e-9)
    odd=[(n,k,a[(n,k,'max')],b[(n,k,'max')]) for n,k,q in a if q=='max' and (n,k,q) in b and far(n,k,'max') and far(n,k,'last')]
    ck(tag+' does the same',not odd,odd[:4]); return r
seen=0
for how,keys in (('module',[k for k,_n in [(r[0],r) for r in MO.listed()]]),('plan',list(M.bench_plans.PLANS))):
    for key in keys:
        if how=='module' and '"CONTROLLER"' not in json.dumps(MO.get(key)): continue
        wipe(); MO.add(key,S) if how=='module' else M.bench_plans.build(S,key); C.view_layer.update()
        for o in unos():
            seen+=1; p=o.flow_program; jobs=J.has_jobs(A,o); ck(f'{key} has its program',not jobs or o.flow_bench.brain==K.KEY and p.code==K.draft(o)!='' and K.maker.allowed(o),o.flow_bench.brain,p.code[:60])
        if any(o.flow_bench.brain for o in unos()): alike(key,2.5)
ck('found them',seen>=14,seen)
# the dimmer: code, knob, and a change of the code
wipe(); M.bench_plans.build(S,'DIMMER'); u=unos()[0]; pot=next(o for o in S.objects if o.flow_bench.kind=='POT'); led=next(o for o in S.objects if o.flow_bench.kind=='LED').name
v=[]
for x in (0,50,100): pot.flow_part.position=x; v.append(A.simulate(1)['parts'][led]['amps'])
print(v); ck('the knob dims',v[0].get('average',v[0]['max'])<v[1].get('average',v[1]['max'])<v[2].get('average',v[2]['max']),v)
sim=M.model.Simulation(C); sim.begin(); sim.step(0); ck('first moment lit',sim.parts['ELECTRIC'][led].through and float(sim.record['ELECTRIC']['table'][0][list(sim.parts['ELECTRIC']).index(led)][1])>.01)
K.maker.open(C,u); ck('opening the code keeps it','analogRead(A0)' in u.flow_program.code); t=K.text_of(u); t.from_string(t.as_string().replace('analogWrite(9, ','analogWrite(9, 0 * ')); ck('not yet on the board',u.flow_program.code!=K.draft(u) and K.ours(u)); K.upload(u); ck('now it is',not K.ours(u) and K.maker.allowed(u)); r=A.simulate(1); ck('the change counts',r['parts'][led]['amps']['max']<1e-6,r['parts'][led]['amps'])
# code that somebody else changed still waits for a yes
u.flow_program.code+='// x'; r=A.simulate(1); ck('others wait',any('waits for you' in f['text'] for f in r['findings']))
# without a compiler the rules stand in
wipe(); M.bench_plans.build(S,'BUTTON'); real=K.command; u=unos()[0]; keep=K.sketch.find; K.sketch.find=lambda *a:None; K._state.update(looked=0,command=None); r=A.simulate(1); ck('stand-in',not any('compiler' in f['text'] for f in r['findings']),r['findings']); ck('says so','pin rules' in importlib.import_module(K.__name__+".panel").state_of(u,[])[0],importlib.import_module(K.__name__+".panel").state_of(u,[])); K.text_of(u).from_string(K.draft(u)+'\n// mine\n'); K.upload(u); r=A.simulate(1); ck('own code needs one',any('compiler' in f['text'] for f in r['findings'])); K.sketch.find=keep; K._state.update(looked=0,command=None)
# save, read and build again
wipe(); M.bench_plans.build(S,'NIGHT'); d=A.read(); A.build(d,clear=True); u=unos()[0]; ck('round trip',u.flow_bench.brain==K.KEY and K.maker.allowed(u) and K.ours(u))
# files of before: the blinking starter in place of the program
u.flow_program.code=K._blinks(A,u,'ARDUINO'); K.text_of(u).from_string(u.flow_program.code); K._state['old']=True; K._tick(); ck('old files are put right',K.ours(u) and 'analogRead(A0)' in u.flow_program.code,u.flow_program.code[:80])
u.flow_program.code=K._blinks(A,u,'ARDUINO')+'//'; K.text_of(u).from_string(u.flow_program.code); K._state['old']=True; K._tick(); ck('changed ones stay',u.flow_program.code.endswith('//'))
# a changed rule changes an untouched program, and leaves an edited one alone
wipe(); M.bench_plans.build(S,'DIMMER'); u=unos()[0]; K._tick(); r=M.bench_make.rule(u,'~9') or [x for x in u.flow_bench.pins if x.mode=='FOLLOW'][0]; r.mode='PWM'; r.duty=30; K._tick(); ck('follows the rule','analogWrite(9, 76' in u.flow_program.code and K.ours(u) and K.draft(u)==u.flow_program.code,u.flow_program.code)
A.change(u.name,{'pins':{r.name:{'does':'BLINK','seconds':1,'duty':50}}}) if 0 else None
K.text_of(u).from_string(K.draft(u)+'// mine'); K.upload(u); old=u.flow_program.code; r.duty=60; K._tick(); ck('leaves edits',u.flow_program.code==old and not K.maker.follows(u)); ck('by rules',not M.brain.by_rules(u))
# the names of the pins mean the same in a sketch as on the board
for b,B in M.boards.BOARDS.items():
    wipe(); A.build({"breadboard":[{"kind":b,"name":"B"}]},clear=True); o=S.objects['B']; names=[(p.label,p.gpio) for p in B.pins if p.gpio is not None and (p.label[0]=='A' and p.label[1:].isdigit() or b in ('NODEMCU','D1MINI') and p.label[0]=='D')]
    if not names: continue
    K.text_of(o,make=True).from_string('void setup(){Serial.begin(115200);'+''.join(f'Serial.println({n});' for n,_g in names)+'}\nvoid loop(){delay(9);}'); K.upload(o,True); K.maker.prepare(o); br=K.maker.make(o,B); br.think(.01,lambda p:0.0); br.think(.02,lambda p:0.0)
    said=''.join(out['s'] for _l,out in br.log.rows).split(); ck(b+' names',said==[str(g) for _n,g in names],list(zip(names,said))); br.close()
# every rule on every board, in both languages, against the rules themselves
def rule(o,pin,mode,**m):
    r=M.bench_make.rule(o,pin,True); r.mode=mode
    for k,x in m.items(): setattr(r,k,x)
for b in M.boards.BOARDS:
    wipe(); A.build({"breadboard":[{"kind":b,"name":"B"}]},clear=True); o=S.objects['B']; B=M.boards.BOARDS[b]
    ps=[p for p in B.pins if p.gpio is not None and 'P' in p.caps and 'D' in p.caps and not set('SF')&set(p.caps)]; an=next(p for p in B.pins if 'A' in p.caps and 'F' not in p.caps)
    ps=list({p.gpio:p for p in ps if p.gpio!=an.gpio}.values())
    plans=[('BLINK',dict(seconds=.4,duty=30)),('FADE',dict(seconds=.8,duty=80)),('PWM',dict(duty=25)),('RULE',dict(source=an.label,when='ABOVE',volts=1.2)),('FOLLOW',dict(source=an.label)),('HIGH',{})]
    for sets in ([plans[0]],plans[:5],[(m,{**x,'flipped':True}) for m,x in plans[1:]]):
        while o.flow_bench.pins: o.flow_bench.pins.remove(0)
        n=0
        for (m,x),p in zip(sets,ps): rule(o,p.label,m,**x); n+=1
        rules=M.brain.Rules(o.flow_bench.pins,B.logic)
        for lang in ('ARDUINO','MICROPYTHON'):
            code=J.write(A,o,lang,b in K.AVR); o.flow_program.language=lang; K.text_of(o,make=True).from_string(code); K.upload(o,False); K.maker.prepare(o); br=K.maker.make(o,B)
            if not isinstance(br,K.runner.Program): ck(f'{b} {lang} runs',False,getattr(br,'text',br),code); continue
            worst=0; volts=lambda pin: B.logic*.6 if pin==an.label else 0.0; say=[]
            sumA,sumB={},{}
            for k in range(1,121):
                clock=k/60; got=br.think(clock,volts); want=rules.think(clock,volts)
                for p in o.flow_bench.pins:
                    sumA[p.name]=sumA.get(p.name,0)+got.get(p.name,('IN',0))[1]; sumB[p.name]=sumB.get(p.name,0)+want[p.name][1]
            odd={p.name:(p.mode,p.flipped,round(sumA[p.name]/120,3),round(sumB[p.name]/120,3)) for p in o.flow_bench.pins if abs(sumA[p.name]-sumB[p.name])/120>.03}
            ck(f'{b} {lang} {n}',not odd and not br.trouble,odd,br.trouble,br.error(),code if odd or br.trouble or br.error() else ''); br.close()
print('BAD',bad)
