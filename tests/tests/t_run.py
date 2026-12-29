exec(open('/tmp/t/t_ctl.py').read().split("for lang,code in ((")[0])
import numpy as np
N=S.flow_net; fps=S.render.fps
cnt='import time\nn=0\nwhile True:\n    n+=1; print(n, time.ticks_ms()); time.sleep(1)\n'
A.build(led('micropython',cnt),clear=True); u=S.objects['Uno']; K.upload(u)
N.live=True; S.frame_end=96; S.frame_set(1); L.refresh(S); R=L._run; L._state['loop']=True
def play(frames,start=None):
    f=start or S.frame_current; out=[]
    for k in range(frames):
        f=f+1 if f<S.frame_end else S.frame_start
        S.frame_set(f); L._follow(S,None); out.append((f,round(L.seconds(S),2)))
    return out
o=play(500); d_,b,c=L.board(S,'Uno'); print(o[-1],c,b.said(c).split('\n')[-3:],R.past); ck('endless',abs(c-501/24)<.06,(c,501/24)); ck('counts on',b.said(c).split('\n')[-2].split()[0]==str(int(c)+1),b.said(c)); ck('clock',L.clock(3725)=='1:02:05')
ck('warnings',isinstance(R.warnings(),list)); print(L.progress(S),R.weight)
L.restart(S); d_,b,c=L.board(S,'Uno'); print(S.frame_current,c,repr(b.said(c)),R.past); ck('restart',c<.1 and b.said(c).count('\n')<=1)
N.run_length='TIMELINE'; play(200); d_,b,c=L.board(S,'Uno'); print(c,S.frame_current); ck('timeline',abs(c-S.frame_current/24)<.06)
# memory
N.run_length='ENDLESS'; S.frame_end=3000; L.restart(S); want=R.weight*150/1e6; type(N).bl_rna; L_=[]
class _N: pass
old=R.make_room
def small(scene):
    w=R.weight; R.weight=N.memory*1e6/150; r=old(scene); R.weight=w; return r
R.make_room=small
play(600); print(len(R.states),R.base,len(R.saved),sorted(R.saved)[:4]); ck('bounded',len(R.states)<=170 and R.base>400)
rec=lambda f:np.array(R.records['ELECTRIC']['q'][f-1-R.base]).copy(); d_,b,c=L.board(S,'Uno'); a=b.said(c); q5=rec(590)
S.frame_set(200); L._follow(S,None); print('back',R.base,len(R.states)); d_,b,c=L.board(S,'Uno'); ck('back',abs(c-200/24)<.06 and b.said(c).split('\n')[-2].split()[0]==str(int(c)+1),(c,b.said(c)[-30:]))
S.frame_set(600); 
for f in range(601,602): S.frame_set(f); L._follow(S,None)
d_,b,c=L.board(S,'Uno'); ck('same again',b.said(c)==a,(b.said(c)[-40:],a[-40:])); ck('same numbers',np.allclose(rec(590),q5))
# fit
R=None; L.drop(); N.run_length='FIT'; N.fit_most=10; S.frame_end=50; S.frame_set(1)
def ticks(n=400):
    for k in range(n):
        bpy.context.scene.frame_current; L._tick()
        if L._run and L._run.sim and not L._run.next and L._run.ready()>=L._goal(S,L._run): break
    L._tick(); return S.frame_end
print('fit endless',ticks()); ck('fit most',S.frame_end==240,S.frame_end)
A.build(led('micropython','from machine import Pin\nimport time\np=Pin(13,Pin.OUT)\np.on(); time.sleep(3); p.off()\nprint("end")\n'),clear=True); K.upload(S.objects['Uno']); S.frame_end=50; L._state['moved']=True
print('fit end',ticks()); ck('fit end',95<=S.frame_end<=98,S.frame_end)
# waits for text
A.build(led('micropython','from machine import Pin\nimport time\np=Pin(13,Pin.OUT)\nn=input("How long? ")\np.on(); time.sleep(float(n)); p.off()\nprint("end")\n'),clear=True); u=S.objects['Uno']; K.upload(u); S.frame_end=50; L._state['moved']=True
print('waits',ticks()); ck('waits',S.frame_end==240); S.frame_set(48); d_,b,c=L.board(S,'Uno'); ck('hungry',b.hungry); K.send(S,u,'2'); print([(t.when,t.text) for t in u.flow_program.typed]); print('answered',ticks()); ck('answered',118<S.frame_end<124,S.frame_end)
S.frame_set(60); ck('on',M.bench_view.doing(u)['13']=='HIGH',M.bench_view.doing(u)); r=A.simulate(5); print(r['serial']); ck('calc same','end' in str(r['serial']))
b=A.read(); print([x for x in b['breadboard'] if x.get('name')=='Uno'][0]['program']); A.build(b,clear=True); ck('typed kept',len(S.objects['Uno'].flow_program.typed)==1)
# late: the playhead has moved on before the change is noticed
N.run_length='ENDLESS'; A.build(led('micropython','while True: print("got", input())\n'),clear=True); u=S.objects['Uno']; K.upload(u); S.frame_end=200; S.frame_set(1); L.drop(); L.refresh(S); L._run.compute(120); S.frame_set(50); L._follow(S,None); K.send(S,u,'yo'); S.frame_set(54); L._follow(S,None); L.refresh(S); L._follow(S,None); d_,b,c=L.board(S,'Uno'); print(c,repr(b.said(c)),L._run.ready()); ck('late text','got yo' in b.said(c)); u.flow_program.typed[0].when=1.0; L.refresh(S); L._follow(S,None); d_,b,c=L.board(S,'Uno'); ck('moved text','got yo' in b.said(c) and 'got yo' in b.said(1.1),b.said(c)); K.send(S,u,'zz'); L.restart(S); ck('forgotten',len(u.flow_program.typed)==0)
# press
N.run_length='TIMELINE'; A.build({"breadboard":[{"kind":"UNO","name":"Uno","pins":{"13":"HIGH"}},{"kind":"RESISTOR","name":"R1","settings":{"resistance":220}},{"kind":"LED","name":"L1"},{"kind":"BUTTON","name":"B1"}],"connections":[["Uno.13","R1.1"],["R1.2","B1.1"],["B1.2","L1.+"],["L1.-","Uno.GND"]]},clear=True)
L._playing=lambda:True; S.frame_end=60; S.frame_set(1); L.drop(); L.refresh(S); L._state['loop']=False; S.frame_set(20); L.press(bpy.context,S.objects['B1'],'closed'); L.refresh(S); S.frame_set(40); L.press(bpy.context,S.objects['B1'],'closed'); L.refresh(S)
def on(f): S.frame_set(f); return S.objects['B1'].flow_part.closed
print([on(f) for f in (1,10,20,30,40,50)]); ck('pressed',[on(f) for f in (1,10,20,30,40,50)]==[False,False,True,True,False,False]); r=A.simulate(2.4,series=['L1'],points=60); print(r['series']['L1']['amps'][::5]); ck('calc press',max(r['series']['L1']['amps'][:15])<1e-4 and max(r['series']['L1']['amps'][22:36])>.005)
import os; L._playing=lambda:False
for nm,fr in (('led',240),):
    N.length=fr/fps; est=L.baked_size(S); bpy.ops.wm.save_as_mainfile(filepath='/tmp/t/sz0.blend',compress=False); bpy.ops.flow_sim.run(); bpy.ops.wm.save_as_mainfile(filepath='/tmp/t/sz1.blend',compress=False); print('SIZE',N.frames,est/1e6,(os.path.getsize('/tmp/t/sz1.blend')-os.path.getsize('/tmp/t/sz0.blend'))/1e6)
print('BAD',bad)
