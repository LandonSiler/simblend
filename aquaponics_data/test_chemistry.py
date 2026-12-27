"""Run: python3 test_chemistry.py"""
import math, random, time
from chemistry import Library
L=Library(); fails=[]
def ok(n,cond,info=""):
    print(("ok   " if cond else "FAIL ")+n,info)
    if not cond: fails.append(n)
def ledger(c0,c1,reps):
    a=L.totals(c0); b=L.totals(c1); worst=0
    for e in L.elements:
        add=sum(r["added"].get(e,0) for r in reps); out=sum(r["to_fish"].get(e,0)+r["to_plants"].get(e,0) for r in reps)
        out+=sum(g*L._elements_of("air_"+k).get(e,0) for r in reps for k,g in r["air"].items())
        size=abs(a.get(e,0))+add+1e-9; worst=max(worst,abs(a.get(e,0)+add-out-b.get(e,0))/size)
    return worst
def run(c,v,t,dt,n,ctx,**k):
    reps=[]
    for _ in range(n):
        c,r=L.step(c,v,t,dt,ctx,**k); v=r["volume_l"]; reps.append(r)
    return c,v,reps
if __name__=="__main__":
    ok("all reactions balance",not any(L.check_reaction(r) for r in L.reactions),len(L.reactions))
    bad=dict(id="x",kind="first_order",key="nitrate",per_day=1,amounts={"nitrate":-1,"nitrite":.5}); ok("unbalanced reaction refused",bool(L.check_reaction(bad)))
    ok("oxygen saturation 20 C, 750 mmHg vs USGS 8.97",abs(L._gas(20,750/760,427)[0]-8.97)<.1,round(L._gas(20,750/760,427)[0],3))
    k=L._constants(25,0); ok("ammonia pKa 25 C near 9.25",abs(-math.log10(k["kn"])-9.246)<.01)
    c=L.fill("reverse_osmosis",1); c={s:0 for s in c}; c["sodium"]=22.99*.001; c["inorganic_carbon"]=.012011
    ok("1 mM baking soda, closed, pH near 8.3",abs(L.readouts(c,1,25)["ph"]-8.3)<.1,round(L.readouts(c,1,25)["ph"],3))
    c2,_,_=run(dict(c,oxygen=.008),1,25,24,10,dict(aeration_per_hour=5)); ph=L.readouts(c2,1,25)["ph"]; ok("same, open to air",7.9<ph<8.5,round(ph,3))
    c=L.fill("reverse_osmosis",1000); L.dose(c,"calcium_carbonate",500); 
    c3,_,_=run(c,1000,25,24,200,dict(aeration_per_hour=5)); r=L.readouts(c3,1000,25); ok("limestone in open water: pH near 8.3, calcium near 20 mg/L",abs(r["ph"]-8.3)<.2 and 15<r["calcium"]<26,(round(r["ph"],2),round(r["calcium"],1)))
    c=L.fill("chloramine_tap",1000); L.dose(c,"sodium_thiosulfate",20); c,_,_=run(c,1000,20,1,1,{}); r=L.readouts(c,1000,20); ok("dechlorinator removes chloramine, frees ammonia",r["chlorine"]<.02 and r["ammonia_total"]>.3,(round(r["chlorine"],4),round(r["ammonia_total"],3)))
    # random stress
    random.seed(1); worst=0; t0=time.time(); neg=0
    for i in range(400):
        w=random.choice(list(L.data["waters"])); v=10**random.uniform(-1,5); c=L.fill(w,v)
        for a in random.sample(list(L.data["additives"]),3): L.dose(c,a,v*10**random.uniform(-4,-.5))
        ctx=dict(aeration_per_hour=random.choice([0,.2,5,50]),light_dli=random.choice([0,20]),water_light_dli=random.choice([0,10]),biofilter_m2=v*random.choice([0,.05,.5]),biofilter_maturity=random.random(),anoxic_fraction=random.random(),
          fish_preset=random.choice(["",*L.data["fish"]]),fish_kg=v*random.uniform(0,.2),plant_preset=random.choice(["",*L.data["plants"]]),plant_m2=v*random.uniform(0,.02))
        dt=random.choice([1/3600,.1,1,6,24]); c0=c; c1,v1,reps=run(c,v,random.uniform(1,40),dt,4,ctx)
        c0=dict(c0); neg+=min(c1.values())<0 or any(x!=x or x==math.inf for x in c1.values()); worst=max(worst,ledger(c0,c1,reps))
    ok("400 random containers: never negative",neg==0,neg); ok("400 random containers: every element accounted for",worst<2e-4,worst)
    # realistic system
    ctx=dict(aeration_per_hour=4,light_dli=17,biofilter_m2=60,biofilter_maturity=1,fish_preset="nile_tilapia",fish_kg=15,feed_g_per_day=200,plant_preset="lettuce",plant_m2=4,anoxic_fraction=.15)
    for dt in(24,2,.25):
        t0=time.time(); n=int(30*24/dt); c,v,reps=run(L.fill("mature_system",1000),1000,26,dt,n,ctx,substep_hours=2); r=reps[-1]["readouts"]
        print("  30 days, step",dt,"h:",{q:round(r[q],2) for q in("ph","ammonia_total","nitrite","nitrate","oxygen","carbon_dioxide","alkalinity_caco3")},f"{(time.time()-t0)/n*1000:.2f} ms/call","grown",round(sum(q["plant_growth_g"] for q in reps)),"fish",round(sum(q["fish_growth_g"] for q in reps)),"ledger",f"{ledger(L.fill('mature_system',1000),c,reps):.1e}")
    q=reps[-96:]; day=-sum(r["air"]["O2"] for r in q); ok("oxygen use per kg feed inside the published 0.5 to 1.0 kg",.5<day/sum(r["fed_g"] for r in q)<1.0,round(day/sum(r["fed_g"] for r in q),2))
    # new filter, no fish, fed ammonia
    c=L.fill("hard_tap",1000); L.dose(c,"sodium_thiosulfate",8); L.dose(c,"potassium_bicarbonate",100); L.dose(c,"ammonium_chloride",11.5); peak=0; done=None
    for d in range(1,46):
        c,r=L.step(c,1000,26,24,dict(aeration_per_hour=4,biofilter_m2=60)); r=r["readouts"]; peak=max(peak,r["nitrite"])
        if done is None and r["ammonia_total"]<.1 and r["nitrite"]<.1: done=d
    ok("new filter cycles in 10 to 21 days with a nitrite spike",peak>1 and done and 10<=done<=21,(done,"days, nitrite peak",round(peak,2)))
    print("FAILED" if fails else "all passed",fails)
