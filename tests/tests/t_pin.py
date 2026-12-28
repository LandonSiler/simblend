exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
V,PM,PLB,W,BO,K=M.bench_view,M.bench_view.pin_menu,M.bench_view.pin_label,M.wiring if hasattr(M,'wiring') else sys.modules[M.__name__+'.wiring'],M.boards,M.bench_make
api=bpy.types.WindowManager.flow_api
def clear():
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
def sim(frames=6):
    C.view_layer.update(); s=M.model.Simulation(C); s.begin()
    for f in range(frames): s.step(f)
    return s
def leg(o,n): return W.leg(o,n)
def row(s,name,k):
    for i,(p,l,_) in enumerate(s.legs()):
        if p.obj.name==name and l==k: return s.record['ELECTRIC']['pins'][-1][i]
# source resistance of a divider: 1k and 1k at 5 V gives 500 ohm
clear(); T=W.Bench(S); sup=T.place('SUPPLY',name='Sup'); r1=T.place('RESISTOR',name='R1',resistance=1000); r2=T.place('RESISTOR',name='R2',resistance=1000)
T.join((r1,0),(sup,0)); T.join((r1,1),(r2,0)); T.join((r2,1),(sup,1)); s=sim(); x=row(s,'R1',1); ck('divider',abs(x[0]-2.5)<.01 and abs(x[3]-500)<2,x); y=row(s,'Sup',0); ck('stiff',y[3]<.1,y)
cap=T.place('CAPACITOR',name='Cap'); T.join((cap,0),(r1,1)); T.join((cap,1),(sup,1)); s=sim(); x=row(s,'R1',1); ck('capacitor ignored',abs(x[3]-500)<2,x)
r3=T.place('RESISTOR',name='Lone'); s=sim(); x=row(s,'Lone',0); ck('lone',x is None or np.isinf(x[3]) ,x)
# menu on every kind of pin, on several boards, all parts and recipes
for b in ('UNO','ESP32','C3MINI','NANO'):
    for label in ({'UNO':('13','A0','5V','GND'),'NANO':('D9','A1','5V','GND'),'ESP32':('D26','D34','3V3','GND'),'C3MINI':('4','0','3V3','GND')}[b]):
        clear(); T=W.Bench(S); u=T.place('CONTROLLER',b,name='U'); k=leg(u,label); rows=[r[0] for r in PM.ready(T,(u,k))]; print(b,label,sorted(PM.abilities(T,(u,k))),rows)
        for key in rows:
            clear(); T=W.Bench(S); u=T.place('CONTROLLER',b,name='U'); k=leg(u,label)
            res=bpy.ops.flow_sim.pin_add(name='U',leg=k,x=0,y=0,do='READY',what=key); T=W.Bench(S); s=sim(); f=s._check_ratings()+s.notes
            ck(f'{b} {label} {key}',res=={'FINISHED'} and not V.now['note'] and len(T.found)>2,(f,V.now['note'])); 
            if key=='LED':
                led=next(o for o in T.found if o.flow_bench.kind=='LED'); a=float(s.record['ELECTRIC']['table'][-1][list(s.parts['ELECTRIC']).index(led.name)][1]); ck('  lit',.004<a<.02,a)
            if f: print('   findings',f)
for kind in [k for _h,ks in PM.COLUMNS for k in ks]:
    for where in ('pin','hole','strip','rail'):
        clear(); V.now['note']=''; T=W.Bench(S); u=T.place('CONTROLLER','UNO',name='U'); T.ensure_board(); bb=next(o for o in T.found if o.flow_bench.kind=='BOARD'); 
        if where=='pin': a=dict(name='U',leg=leg(u,'A0'),x=0,y=0)
        else:
            a=dict(name='',leg=0,x=30 if where!='rail' else 31,y=5 if where!='rail' else 17)
            if where=='strip': T.add('WIRE',30,3,33,3); 
        n=len(B.items(S)); C.view_layer.objects.active=None; bpy.ops.flow_sim.pin_add(do='PART',what=kind,**a); T=W.Bench(S); ob=C.view_layer.objects.active
        if ob is None: ck(kind+where,False,V.now['note']); continue
        if where=='pin': good=T.joined((u,a['leg']),(ob,PM._leg_for(kind,{'ANALOG','IN'})))
        else: good=any(T.group((ob,k))==T.root(T.layout.net(a['x'],a['y'])) for k in range(len(B.legs(ob))))
        rooms=all(V.Room(T.found,(o,)).fits(o.flow_bench) for o in T.found if o.flow_bench.kind!='BOARD')
        ck(f'{kind} {where}',good and rooms and ob.flow_bench.kind==kind and not V.now['note'],(good,rooms,len(T.found)-n,V.now['note'])) 
# label
clear(); made=PL.build(S,'BLINK') if 'PL' in globals() else M.bench_plans.build(S,'BLINK'); net=S.flow_net; net.live=False; C.view_layer.update(); bpy.ops.flow_sim.run(); S.frame_set(5)
f=B.items(S); lay=B.Layout(f); u=next(o for o in f if o.flow_bench.kind=='CONTROLLER')
pr=C.preferences.addons[M.__name__].preferences
for p in ('SIMPLE','STANDARD','MEASURE','ALL'):
    bpy.ops.flow_sim.pin_label(preset=p); k=leg(u,'13'); print(p,PLB.describe(S,f,lay,B.legs(u)[k][:2],u,k))
for o in f:
    if o.flow_bench.kind=='BOARD': continue
    for k in range(len(B.legs(o))) if o!=u else (leg(u,'5V'),leg(u,'GND'),leg(u,'A0')): print('  ',PLB.describe(S,f,lay,B.legs(o)[k][:2],o,k))
print(PLB.describe(S,f,lay,(40,12))); print(PLB.describe(S,f,lay,(20,0)))
r=next(o for o in f if o.flow_part.role=='RESISTOR'); x,y=B.legs(r)[0][:2]; print(PLB.describe(S,f,lay,(x,y)))
print('BAD',bad)
