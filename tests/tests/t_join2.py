exec(open('/tmp/t/t_join.py').read().split("g,r,p,low,top,uno,t,se,pin=scene()")[0])
W,BN,N=M.wiring,M.bench_nodes,M.nodes
import json
net.live=False
def names(t): return sorted(BN._drawn(t),key=str)
# autoplace and join
T=W.Bench(S); uno=T.place('CONTROLLER','UNO','Uno'); r=T.place('RESISTOR',name='R1',resistance=330); l=T.place('LED',name='Led'); btn=T.place('BUTTON',name='Btn'); rel=T.place('RELAY',name='Rel'); lv=T.place('LEVEL',name='Lv'); sup=T.place('SUPPLY',name='Sup')
print({o.name:(o.flow_bench.kind,o.flow_bench.x,o.flow_bench.y,o.flow_bench.x2,o.flow_bench.y2) for o in B.items(S)})
P=lambda o,n:(o,W.leg(o,n))
ck('names',W.leg(uno,'D13')==W.leg(uno,'13')==W.leg(uno,'GPIO13') and W.leg_names('RELAY')==['Coil','Coil.2','COM','NO'],W.leg_names('RELAY'))
T.join(P(uno,'13'),P(r,'1')); T.join(P(r,'2'),P(l,'+')); T.join(P(l,'-'),P(uno,'GND')); K.rule(uno,'13',True).mode='HIGH'
for a in ('5V',): T.join(P(lv,'+'),P(uno,a))
T.join(P(lv,'-'),P(uno,'GND')); T.join(P(lv,'Out'),P(uno,'A0')); T.join(P(btn,'1'),P(uno,'GND')); T.join(P(btn,'2'),P(uno,'2')); T.join(P(rel,'Coil'),P(uno,'7')); T.join(P(rel,'Coil.2'),P(uno,'GND'))
wires=[o for o in B.items(S) if o.flow_bench.kind=='WIRE']; print(len(wires),'wires')
g=T.groups(); ck('groups apart',len({T.group(P(uno,x)) for x in ('13','GND','5V','A0','2','7')})==6)
sim=run(); ck('led lit',abs(val(sim,'Led','flow')-(5-1.8)/(330+25+10))<4e-4,val(sim,'Led','flow')); print(sim.notes)
lamp=X.box(C,'Lamp','LOAD',(20,5,0),(1,1,1),volts=5,watts=.05); fet=X.box(C,'Fet','TRANSISTOR',(24,5,0),(1,1,1),transistor_type='MOSFET')
C.view_layer.update(); T.look(); T.lead(P(uno,'13'),lamp); ck('lead again is same',T.lead(P(uno,'13'),lamp)==T.lead(P(uno,'13'),lamp))
sim=run(); ck('lamp by lead',val(sim,'Lamp','watts')>.04,val(sim,'Lamp','watts'))
# nodes
t=N.ensure(S); N.refresh(S,True); print(*names(t),sep='\n'); bn=BN.bench_nodes(t); ck('bench nodes',set(o.name for o in bn)=={'Uno','R1','Led','Btn','Rel','Lv','Sup'})
ck('link to lamp',['Uno',W.leg(uno,'13'),'Lamp','IN'] in names(t)); before=names(t); N.refresh(S); ck('stable',names(t)==before)
for o,n in bn.items(): print(o.name,tuple(round(v) for v in n.location),BN._tall(n))
def lk(a,i,b,j): t.links.new(bn[b].inputs[j] if b in bn else N.part_nodes(t)[b].inputs[j],bn[a].outputs[i])
# draw: pin 9 to the gate
with N.quiet(): lk(uno,W.leg(uno,'9'),fet,'Base')
N.refresh(S); ck('gate lead made',any(o.flow_bench.kind=='TERMINAL' and o.flow_bench.out==fet for o in B.items(S))); ck('gate link stays',['Uno',W.leg(uno,'9'),'Fet','COIL'] in names(t),names(t)[-3:])
# cut it
for x in list(t.links):
    if x.to_node==N.part_nodes(t).get(fet):
        with N.quiet(): t.links.remove(x)
n0=len(B.items(S)); N.refresh(S); ck('gate lead gone',not any(o.flow_bench.kind=='TERMINAL' and o.flow_bench.out==fet for o in B.items(S)),(n0,len(B.items(S))))
# draw between bench parts
with N.quiet(): lk(sup,0,rel,2)
N.refresh(S); T.look(); ck('jumper made',T.joined(P(sup,'+'),P(rel,'COM')))
x=next(x for x in t.links if {x.from_node,x.to_node}=={bn[uno],bn[r]})
with N.quiet(): t.links.remove(x)
N.refresh(S); T.look(); ck('jumper gone',not T.joined(P(uno,'13'),P(r,'1')),names(t))
with N.quiet(): t.nodes.remove(bn[l])
N.refresh(S); ck('node gone, part gone','Led' not in bpy.data.objects)
K.remove([rel]); N.refresh(S); ck('part gone, node gone',len(BN.bench_nodes(t))==5)
# drag out of a pin
bn=BN.bench_nodes(t); 
r0=M.nodes.FLOW_OT_extend
try:
    print(bpy.ops.flow_sim.extend(node=bn[uno].name,side=f"OUT {W.leg(uno,'8')}",role='RELAY',location=(900,900)))
except Exception as e: print('op',e)
# many wires on one pin
T.look(); rs=[T.place('RESISTOR',name=f'M{k}') for k in range(24)]; [T.join(P(q,'1'),P(uno,'10')) for q in rs]; T.look(); ck('many on a pin',all(T.joined(P(q,'1'),P(uno,'10')) for q in rs) and len({T.group(P(q,'2')) for q in rs})==24); print(len(T.layout.boards),'boards')
ck('no hole twice',len([h for o in B.items(S) if o.flow_part.role!='NONE' and not M.bench_view.loose(o.flow_bench.kind,o.flow_bench.board) for h in [l[:2] for l in B.legs(o)]])==len({h for o in B.items(S) if o.flow_part.role!='NONE' and not M.bench_view.loose(o.flow_bench.kind,o.flow_bench.board) for h in [l[:2] for l in B.legs(o)]}))
print('BAD',bad)
