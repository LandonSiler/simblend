exec(open('/tmp/t/t_api.py').read().split('d=A.describe()')[0])
import importlib,math
D_='bl_ext.user_default.flow_sim.'; L=importlib.import_module(D_+'modules'); mt=importlib.import_module(D_+'matter'); cv=importlib.import_module(D_+'chem_view'); rx=importlib.import_module(D_+'reactor'); ch=importlib.import_module(D_+'chemistry')
near=lambda a,b,t:abs(a-b)<=t
def tank(name,contents,L_=1.0,x=0,**k):
    return {"name":name,"type":"TANK","contents":contents,"settings":{"fill":50,"unrealistic":True,"capacity":L_*2/3.785411784,**k},"location":[x,0,1]}
def run(parts,sec,links=(),**net):
    wipe(); A.build({"parts":parts,"connections":list(links),"settings":net},clear=True); return A.simulate(sec)
last=lambda r,n,k:r['parts'][n][k]['last']
# library: every reaction balances and names chemicals that exist
for row in mt.REACTIONS:
    left,right=ch.parse(row[0],water=True)[:2]
    if left: 
        t={}
        for side,s in ((left,1),(right,-1)):
            for f,n in side.items():
                for e,m in ch.atoms(f).items() if hasattr(ch,'atoms') else (): t[e]=t.get(e,0)+s*n*m
        ck('balance '+row[0],all(abs(v)<1e-9 for v in t.values()),t)
ck('counts',(len(cv.everything()),len(cv.links()))==(126,108),(len(cv.everything()),len(cv.links())))
for n,c,ph,tol in (('hcl',{'HCl':3.646},1.1,.08),('vinegar',{'CH3COOH':50},2.41,.1),('soda',{'NaHCO3':8.4},8.2,.25),('lime',{'Ca(OH)2':5},12.5,.25)):
    o=rx.sample(c,5); ck(n,near(o['ph'],ph,tol),o['ph'])
o=A.mix({'CH3COOH':50,'NaHCO3':60}); ck('volcano',14<o['gases_liters']['CO2']<18 and o['celsius']<19,o)
o=A.mix({'NaCl':5,'KNO3':5}); ck('unknown',not o['known'] and o['result'][0].startswith('Unknown'),o)
o=A.mix({'Unobtanium':3,'NaCl':1}); ck('odd',o['not_in_the_library']==['Unobtanium'] and not o['known'],o)
o=A.mix({'HCl':3,'NaOH':3.291}); ck('neutral',o['known'] and near(o['ph'],7,1.7) and o['celsius']>20.8,o)
o=A.mix({'Pb(NO3)2':3.3,'KI':3.3}); ck('golden',near(o['solids_formed_g'].get('PbI2',0),4.4,.6),o)
o=A.mix({'NH4Cl':.05,'NaHCO3':.3,'Nitrifiers':.1}); ck('nitrify',len(o['reactions'])==2,o)
# nitrogen is kept
wipe(); r=run([tank('T',{'NH4Cl':.05,'NaHCO3':.3,'Nitrifiers':.1},10)],86400*6,time_scale=43200)
g=r['parts']['T']['grams_per_liter']; got=g.get('NO3-',0)/62.005+g.get('Ammonia',0)/17.03+g.get('Nitrite',0)/47.01; ck('nitrogen',near(got,.05/53.49,3e-5) and near(r['parts']['T']['gallons']['last'],r['parts']['T']['gallons']['min'],1e-4) and g.get('NO3-',0)>.04,(got,g))
# electricity
r=run([tank('T',{'Na2SO4':50}),{"name":"E","type":"CELL","tank":"T","settings":{"anode":"PLATINUM","cathode":"PLATINUM"},"location":[0,3,1]},{"name":"G","type":"GENERATOR","settings":{"volts":6},"location":[3,3,1]}],600,[["G","E.IN"]],time_scale=10)
amps=last(r,'E','amps'); gas=last(r,'T','gas_liters_per_minute'); want=amps/96485*(1/2+1/4)*8.314*293.15/101325*1000*60; ck('faraday',amps>1 and near(gas,want,.12*want),(amps,gas,want))
r=run([tank('T',{'Na2SO4':50}),{"name":"E","type":"CELL","tank":"T","location":[0,3,1]},{"name":"G","type":"GENERATOR","settings":{"volts":1.1},"location":[3,3,1]}],5,[["G","E.IN"]]); ck('too low',last(r,'E','amps')<1e-3 and any('needs about' in f['text'] for f in r['findings']),r['findings'])
r=run([tank('H',{'NaCl':1},insulated=True),{"name":"R","type":"RESISTOR","settings":{"resistance":1.44,"max_watts":300},"heats":"H","location":[0,3,1]},{"name":"G","type":"GENERATOR","settings":{"volts":12},"location":[3,3,1]}],300,[["G","R.IN"]],time_scale=10)
ck('heater',near(last(r,'H','celsius')-20,last(r,'R','watts')*300/4184,.7),(last(r,'H','celsius'),last(r,'R','watts')))
r=run([tank('S',{'CH3COOH':50,'NaHCO3':10},sealed=True)],60); ck('sealed',last(r,'S','psi')>5,last(r,'S','psi'))
# pipes carry it, and nothing gets lost
r=run([{**tank('A',{'KNO3':10},20,fill=60),"location":[0,0,3]},{**tank('B',{},20,fill=10),"location":[3,0,1]},{"name":"P","type":"PIPE","radius":.012}],120,[["A","P"],["P","B"]])
sim=M.model.Simulation(C); sim.begin(); at=sim.reacts.at["NO3-"]
def whole(): return float((sim.conc[:,at]*sim.volume).sum()+sum(sim.conc[p.nodes[0],at]*(p.volume-sim.volume[p.nodes[0]]) for p in sim.parts['FLUID'].values() if p.role=='TANK'))
sim.step(0); v0=whole(); [sim.step(f) for f in range(1,80)]; v1=whole(); ck('carried',near(v1/v0,1,.01) and sim.conc[sim.parts['FLUID']['B'].nodes[0],at]>1e-3,(v0,v1))
# board and probe
wipe(); A.add_module('pH Keeper',undo=False); C.view_layer.update(); r=A.simulate(260); ck('keeper',near(last(r,'Water Tank','ph'),6.5,.25) and r['parts']['Pump Relay']['on']['max']==1 and last(r,'Pump Relay','on')==0,last(r,'Water Tank','ph'))
a=A.read(); wipe(); A.build(a,clear=True); C.view_layer.update(); b=A.read(); ck('round trip',[(p['name'],p.get('contents'),p.get('settings')) for p in a['parts']]==[(p['name'],p.get('contents'),p.get('settings')) for p in b['parts']] and a['breadboard']==b['breadboard'])
# off: as before
wipe(); r=run([tank('T',{'HCl':3.6,'NaOH':4})],5,chem_library=False); ck('switch',(('ph' not in r['parts']['T']) or not r['parts']['T']['ph']),r['parts']['T'].keys()); S.flow_net.chem_library=True
print('BAD',bad)
