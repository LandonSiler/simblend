exec(open('/tmp/t/t_api.py').read().split("\n")[0])
import time, numpy as np, math
from importlib import import_module as im
L=M.live; mods=im(M.__name__+'.modules'); tags=im(M.__name__+'.tags'); bad=0
def ck(n,ok,more=''):
    global bad
    bad+=not ok; print('ok ' if ok else 'BAD',n,more if not ok else '')
net=C.scene.flow_net; key=lambda w:[r[0] for r in mods.listed() if w in r[0]][0]
def compiled():
    for o in bpy.data.objects:
        m=M.brain.maker_of(o) if o.type=='MESH' and o.flow_bench.kind=='CONTROLLER' else None
        if m: m.prepare(o)
def fresh(k):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    L.drop(); L._state.update(turned=-math.inf,rough=False); mods.add(key(k),C.scene); C.view_layer.update(); compiled(); L.set_live(C.scene.flow_net,True); C.scene.frame_set(1); L.refresh(C.scene); return L._run
def rec(r,a,b): return {d:{k:[np.array(x) for x in v[a-r.base:b-r.base]] for k,v in q.items() if k in('head','q','table','level','pins')} for d,q in r.records.items()}
def far(a,b):
    w=0
    for d in a:
        for k in a[d]:
            if len(a[d][k])!=len(b[d][k]): return 9
            for x,y in zip(a[d][k],b[d][k]):
                if x.dtype.kind=='f' and x.size: e=float(np.nanmax(abs(x-y))/max(np.nanmax(abs(x)),1e-9)); w=max(w,e); e>1e-4 and print("   ",d,k,e,int(np.nanargmax(abs(x-y))),x.ravel()[np.nanargmax(abs(x-y))],y.ravel()[np.nanargmax(abs(x-y))])
    return w
playing=[False]; L._playing=lambda:playing[0]
for mod,role,k,v in (('dimmer','POTENTIOMETER','position',80),('dimmer','POTENTIOMETER','position',0),('night','SENSOR','lux',5),('temperature','SENSOR','degrees',150),('high-tank','VALVE','opened',20),('bypass','VALVE','opened',35),
                     ('mosfet','MOTOR','motor_load',120),('step-down','PWM','duty',30),('solar','SOLAR','sunlight',40)):
    try: r=fresh(mod)
    except IndexError: print('no module',mod); continue
    parts=[o for o in C.scene.objects if o.flow_part.role==role]
    if not parts: print('no',role,'in',mod,{o.flow_part.role for o in C.scene.objects}); continue
    r.compute(12); setattr(parts[0].flow_part,k,v); C.scene.frame_current; C.scene.frame_set(7); sim=r.sim
    L._state['touched']=True; L._state['moved']=False; done=L.refresh(C.scene,seconds=.01)
    ck('goes on with the same parts '+mod,done and r.sim is sim and r.next is None,(done,r.sim is sim)); r.compute(18-r.ready()); a=rec(r,6,18)
    # the same as an animated setting, which has its value from the same frame on
    was=getattr(parts[0].flow_part.bl_rna.properties[k],'default'); L._state.update(turned=-math.inf); L._state['touched']=True; L.refresh(C.scene); ck('looks at all anew',L._run.sim is not sim and not L._state['rough'])
    r=fresh(mod); o=[o for o in C.scene.objects if o.flow_part.role==role][0]; o.keyframe_insert('flow_part.'+k,frame=1); setattr(o.flow_part,k,v); o.keyframe_insert('flow_part.'+k,frame=7)
    for c in [c for q,c in L._curves(o)[0]]:
        for p in c.keyframe_points: p.interpolation='CONSTANT'
    C.scene.frame_set(1); L.drop(); L.refresh(C.scene); r=L._run; r.compute(18-r.ready()); b=rec(r,8,18); a={d:{k:v[2:] for k,v in q.items()} for d,q in a.items()}
    ck('same numbers '+mod,far(a,b)<5e-3,far(a,b))
# the 3D animation waits, the numbers do not
r=fresh('dimmer'); pot=[o for o in C.scene.objects if o.flow_part.role=='POTENTIOMETER'][0]; playing[0]=True; r.compute(20)
f=net.electric_field; grab=lambda:[round(p.value,5) for p in f.data.attributes['flow_potential'].data]
C.scene.frame_set(5); L._state['touched']=True; L.tick(); was=grab()
for i in range(10):
    pot.flow_part.position=50+4*i; L._state['touched']=True; L.tick(); C.scene.frame_set(6+i)
ck('3D waits',grab()==was); ck('numbers go on',r.ready()>=15 and L.turning(),r.ready()); lines=M.readout(C,pot); print(lines)
ck('value follows',abs(float(lines[0].split()[0])-4.99*.86)<.12,lines); ck('nothing far ahead',r.ready()<=17,r.ready())
time.sleep(.4); 
for _ in range(60): L._state['touched']=True; L.tick()
C.scene.frame_set(17); ck('3D goes on',grab()!=was); ck('settled',not L._state['rough'] and L._run.ready()>17,L._run.ready())
# recorded turns
net.record_inputs=True; net.run_length='TIMELINE' if 'TIMELINE' in [e.identifier for e in net.bl_rna.properties['run_length'].enum_items] else net.run_length
old=pot.flow_part.position; C.scene.frame_set(20); L.turn(C,pot,'position',20,True); C.scene.frame_set(21); L.turn(C,pot,'position',10)
cu=[c for p,c in L._curves(pot)[0]][0]; ck('recorded',[round(cu.evaluate(f)) for f in (1,10,19,20,21,60)]==[round(old)]*3+[20,10,10],[cu.evaluate(f) for f in (1,10,19,20,21,60)])
L._state['touched']=True; L.tick(); sim=L._run.sim; C.scene.frame_set(22); L.turn(C,pot,'position',5); L._state['touched']=True
for _ in range(30): L.tick()
playing[0]=False
# labels
for role,kind in (('SWITCH','FLIP'),('POTENTIOMETER','TURN'),('VALVE','TURN'),('CABLE',None)):
    o=bpy.data.objects.new('x',bpy.data.meshes.new('x')); o.flow_part.role=role; c=tags.controls(o); ck('controls '+role,(c[0][0] if c else None)==kind,c)
o.flow_part.role='SENSOR'
for s in tags.SENSES:
    o.flow_part.sensor_type=s; n=tags.knob_of(o)
    for share in (0,.25,.5,1): ck('there and back',abs(tags._share(n,tags._value(n,share))-share)<.01,(s,share))
    ck('text',tags.controls(o)[0][3],s)
o.flow_part.sensor_type='MOTION'; ck('motion',tags.controls(o)==(('FLIP','motion',False,'No motion'),))
o.flow_part.sensor_type='LEVEL'; ck('no knob for what it watches',tags.controls(o)==())
print('BAD',bad)
