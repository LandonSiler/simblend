exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import json,time
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
import importlib; X=importlib.import_module('bl_ext.user_default.flow_sim.extend')
import importlib
K=importlib.import_module('bl_ext.user_default.flow_sim.extensions.flow_controller'); A=bpy.types.WindowManager.flow_api; L=M.live
bpy.ops.flow_controller.distrust(); K.sketch.shutil.rmtree(K.folder("built"),1)
def led(lang,code): return {"breadboard":[{"kind":"UNO","name":"Uno","program":{"language":lang,"code":code}},{"kind":"RESISTOR","name":"R1","settings":{"resistance":220}},{"kind":"LED","name":"L1"}],
 "connections":[["Uno.13","R1.1"],["R1.2","L1.+"],["L1.-","Uno.GND"]]}
ino='void setup(){pinMode(13,OUTPUT);Serial.begin(9600);}\nvoid loop(){digitalWrite(13,HIGH);Serial.println("on");delay(500);digitalWrite(13,LOW);delay(500);}\n'
py='from machine import Pin\nimport time\np=Pin(13,Pin.OUT)\nwhile True:\n    p.toggle(); print("t"); time.sleep(.5)\n'
for lang,code in (('arduino',ino),('micropython',py)):
    print(lang); ck('valid',A.validate(led(lang,code),clear=True)==[],A.validate(led(lang,code)))
    A.build(led(lang,code),clear=True); u=S.objects['Uno']
    r=A.simulate(1); print(r['findings']); ck('gate',any('waits for you' in f['text'] for f in r['findings']) and r['parts']['L1']['amps']['max']<1e-3)
    K.upload(u); t=time.time(); r=A.simulate(3); print(round(time.time()-t,2),r['findings'],r['serial'],r['parts']['L1']['amps']); ck('blinks',r['parts']['L1']['amps']['max']>.005 and r['parts']['L1']['amps']['min']<1e-4)
    ck('said',str(r['serial']).count('on' if lang=='arduino' else 't')>=3)
    b=A.read(); ck('round',[x for x in b['breadboard'] if x.get('name')=='Uno'][0]['program']=={'language':lang,'code':code}); A.build(b,clear=True); ck('still allowed',K.maker.allowed(S.objects['Uno']))
    # live
    net.live=True; S.frame_set(1); L.refresh(S); L._run.compute(90); f=S.render.fps; w=[]
    for s in (.2,.7,1.2): S.frame_set(int(1+s*f)); w.append(M.bench_view.doing(S.objects['Uno'])['13'])
    ck('live',w in(['HIGH','LOW','HIGH'],['LOW','HIGH','LOW']),w); net.live=False
#CUT
print(A.validate(led('arduino','void setup(){}'))); print(A.validate(led('arduino','#include <Foo.h>\nvoid setup(){}\nvoid loop(){}'))); print(A.validate(led('micropython','x=\n'))); print(A.validate(led('micropython','import time\nprnt(3)')))
A.build(led('arduino',ino.replace('delay(500);}','dely(500);}')),clear=True); u=S.objects['Uno']; K.upload(u); r=A.simulate(1); print(r['findings']); ck('mistake',any("line 2" in f['text'] for f in r['findings']))
for i in range(40):
    m=K.mistakes(u); K._lint_step(); time.sleep(.1)
print(K.mistakes(u)); ck('lint',K.mistakes(u) and K.mistakes(u)[0][:2]==(2,'error'))
for b in M.boards.BOARDS:       # starters
    for lang in ('ARDUINO','MICROPYTHON'):
        A.build({"breadboard":[{"kind":b,"name":"B"}]},clear=True); o=S.objects['B']; o.flow_program.language=lang; K.maker.open(bpy.context,o); r=A.simulate(1.2); f=[x['text'] for x in r['findings']]; s=str(r['serial'])
        print(b,lang,f,s[:60]); ck('starter '+b+lang,'reads' in s and not [x for x in r['findings'] if x['serious']] if r['findings'] and 'serious' in r['findings'][0] else 'reads' in s)
print(bpy.ops.flow_sim.run())
net.live=True; S.frame_set(1); L.refresh(S); L._run.compute(40); S.frame_set(30); d_,b_,c_=L.board(S,'B'); print('LONE',len(L._run.states),b_ and b_.said(c_)); ck('lone live',b_ and 'reads' in b_.said(c_)); net.live=False
# elsewhere
o=S.objects['B']; o.flow_program.language='MICROPYTHON'; p=K._path(o); K.editor.write(p,K.draft(o),'MICROPYTHON',o.flow_bench.board); K._files['B']=p; print(p); K._watch(); time.sleep(.02)
open(p,'w').write('print("new")\n'); K._watch(); ck('watch',o.flow_program.code=='print("new")\n' and K.draft(o)=='print("new")\n',o.flow_program.code)
K.text_of(o).from_string('print("b")\n'); K._watch(); ck('to file',open(p).read()=='print("b")\n'); r=A.simulate(1); print(r['serial'])
X.switch('flow_controller',False); r=A.simulate(1); print(r['findings']); X.switch('flow_controller',True); r=A.simulate(1); print(r['serial'],r['findings'])
print('BAD',bad)
