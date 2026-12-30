exec(open('/tmp/t/t_api.py').read().split('d=A.describe()')[0])
import importlib,math
D_='bl_ext.user_default.flow_sim'; g=lambda n:importlib.import_module(D_+'.'+n); M=importlib.import_module(D_)
cp,ev,cn,fo,ht,cv,md=[g(n) for n in ('config_pages','extend_view','canvas','forms','help_text','chem_view','model')]
C=bpy.context; S=C.scene; N=S.flow_net
class Reg: x=y=0; width=1700; height=1000
def draw(key,size=(1700,1000)):
    ev.go(key); ev.now['clock']+=3
    lay=[cn.Canvas(1.0) for _ in range(4)]; ev._detail(*lay,ev._find(key),(246,0,*size),Reg,1.0)
    vals=[v for l in lay for v in l.tris[:]+l.ends]; ck('finite '+key,all(math.isfinite(v[0]) and math.isfinite(v[1]) for v in vals),size); return lay
def spots(l): return {(s[4],s[5]) for c in l for s in c.spots}
# every setting of every page has a symbol that exists and an explanation
def check(key):
    for *_x,rows in cp.plans(key):
        for one in rows:
            if one[0] not in ('SET','SLIDE'): 
                if one[0]=='GO': ck('icon '+one[2],one[1] in cn.ICONS)
                continue
            k=one[2] if len(one)>2 else key; own=cp.own(k); p=own.bl_rna.properties[one[1]]; icon,what,when,title=fo.meaning(k,own,p)
            ck(f'icon {key} {one[1]}',icon in cn.ICONS,icon)
            if key not in ('@FLUID','@POWER','@LABELS'): ck(f'told {key} {one[1]}',len(what)>8 and len(when)<150,what)
    for t in cp.plans(key): ck('panel icon',t[2] in cn.ICONS,t[:3])
for liquid in ('CUSTOM','HONEY','WATER'):
    N.liquid=liquid
    for r in ('FIT','ENDLESS'): N.run_length=r; [check(k) for k in cp.PAGES]
S.flow_loads.side=10; S.flow_loads.auto_bend=False; check('@LOADS'); S.flow_loads.side=0; S.flow_loads.auto_bend=True
for k in cp.PAGES:
    for size in ((1700,1000),(900,420),(520,1000),(1700,3000)): draw(k,size)
for key in ht.CHAINS:
    for step in ht.CHAINS[key]: ck('chain '+step[1],step[0] in cn.ICONS and (len(step)<4 or step[3] is None or step[3] in cp.PAGES))
for key in ht.SYMBOLS.values(): ck('symbol '+key,key in cn.ICONS)
for (role,label,_t) in M.ROLES: ck('role symbol '+role,role=='NONE' or cp.SYMBOL.get(role) in cn.ICONS); ck('about',cp._about(role))
# parts: grouped, every one explained
for role,label,_t in M.ROLES:
    if role in ('MCU','NONE'): continue
    bpy.ops.mesh.primitive_cube_add(); o=C.object; o.flow_part.role=role
    if role=='CABLE': o.flow_part.metal='CUSTOM'
    if role=='BATTERY': o.flow_part.technology='CUSTOM'
    if role=='PUMP': o.flow_part.powered=True; o.flow_part.watts_set=True
    check('@PART'); names=[r[1] for t in cp.plans('@PART') for r in t[4] if r[0]=='SET']; ck('once '+role,len(names)==len(set(names)),names); draw('@PART',(1700,2400)); draw('@PART',(700,500))
    print('  ',role,[(t[0],len([r for r in t[4] if r[0]=='SET'])) for t in cp.plans('@PART')])
# the fields list their parts, and a click selects one
lay=draw('@VOLTS',(1700,2400)); sel=[s for s in spots(lay) if s[0]=='SELECT']; ck('parts listed',len(sel)==5,sel)
ev.click(C,'SELECT',sel[0][1]); ck('selected',C.object.name==sel[0][1] and ev.now['page']=='@PART',C.object)
ev.click(C,'SELECT','nothing'); ck('gone part',ev.now['note'][1]); C.object.hide_set(True); n=C.object.name; ev.click(C,'SELECT',n); ck('hidden told',ev.now['note'][1]); bpy.data.objects[n].hide_set(False)
ck('counts',cp._counts()['@VOLTS']>10 and cp._counts()['@WATER']==6,cp._counts())
# every type stands once in the groups, and values have names
ks=[k for _t,ks in cp.KINDS for k in ks]; ck('types',sorted(ks)==sorted(r[0] for r in M.ROLES),set(r[0] for r in M.ROLES)^set(ks))
for t,name,v in (('12 V','Voltage','12 V'),('3.2 mA','Current','3.2 mA'),('0.2 W lost','Lost as heat','0.2 W'),('pH 7.08','Acidity (pH)','7.08'),('71 gal (5%)','Holds','71 gal (5%)'),('holds 3 gal','Holds','3 gal'),('68 F (20 C)','Temperature','68 F (20 C)'),('from 1 to 2 V','Range','from 1 to 2 V'),('40 Wh (50%)','Stored','40 Wh (50%)')): ck('value '+t,cp._value(t)[2:]==(name,v),cp._value(t))
ck('no name',cp._value('Blown')==('TEXT','Blown'))
# pieces of a structure are explained too
lv=g('loads_view'); mc=g('loads')
for use in ('AUTO','PLATE','WEIGHT','PUSH','NONE'):
    for metric in (0,1):
        S.flow_loads.metric=bool(metric); bpy.ops.object.select_all(action='DESELECT'); bpy.ops.mesh.primitive_cube_add(); o=C.object; o.flow_load.use=use
        for t in lv._edit_plans(o,None,metric):
            for r in t[4]:
                if r[0]=='SET': p=o.flow_load.bl_rna.properties[r[1]]; m=fo.meaning('ONE',o.flow_load,p); ck(f'piece {use} {r[1]}',m[0] in cn.ICONS and m[1],m)
        bpy.data.objects.remove(o)
import time
for k in ('@SIM','@VOLTS','@PART'):
    ev.go(k); ev.now['clock']+=3; t=time.perf_counter()
    for _ in range(20): lay=[cn.Canvas(1.0) for _ in range(4)]; ev._detail(*lay,ev._find(k),(246,0,1700,1000),Reg,1.0)
    a=(time.perf_counter()-t)*50; t=time.perf_counter(); [cp.digest(cp.plans(k)) for _ in range(20)]; print('  time',k,round(a,1),'ms, digest',round((time.perf_counter()-t)*50,1))
# the speed of time in words
for v,t in ((1,'1 second'),(60,'1 minute'),(90,'1.5 minutes'),(3600,'1 hour'),(172800,'2 days')): ck('span',cp._span(v)==t,cp._span(v))
ev.click(C,'PICK',('@SIM','time_scale',3600.0)); ck('an hour',N.time_scale==3600 and any(o[1] for *_x,rows in cp.plans('@SIM') for r in rows if r[0]=='CHIPS' for o in r[2])); N.time_scale=1
# the steps on the first page lead on
sp=spots(draw('@SIM')); ck('steps',{('PAGE','@PART'),('PAGE','@LINKS'),('PAGE','@LABELS'),('PAGE','@VOLTS'),('PAGE','@LOADS')}<=sp)
# menu: lists fold, and a low editor opens only the one that is needed
def rail(high):
    """All that the menu shows, from its top to its foot"""
    out,ev.now['rail']=set(),0.0
    while True:
        c=cn.Canvas(1.0); ev._rail(c,0,0,246,high,1.0); out|={(s[4],s[5]) for s in c.spots}
        ck('in its room',all(-1<=s[1] and s[3]<=high for s in c.spots))
        if ev.now['rail']>=ev.now['rail_most']: return out
        ev.now['rail']+=40
heads={('PAGE','@SIM'),('PAGE','@PART'),('FOLD','look'),('PAGE',None),('PAGE','updates')}; exts={('PAGE',r['id']) for r in g('extend').rows()}
ev._ease.clear(); ev.go('@SIM'); ck('all',{('PAGE',k) for k in cp.PAGES}|exts<=rail(1000))
for high in (200,300,420):
    ev.click(C,'PAGE','@FLUID'); r=rail(high); ck(f'low look {high}',heads|{('PAGE','@FLUID'),('PAGE','@LABELS')}<=r and ('PAGE','@VOLTS') not in r,r)
    ev.click(C,'PAGE','@WATER'); r=rail(high); ck(f'low sim {high}',heads|{('PAGE',k) for k in cp.PAGES if cp.PAGES[k][4] in ('','sim')}<=r and not exts&r,r)
    ev.click(C,'FOLD','open'); r=rail(high); ck(f'low extensions {high}',len(exts)>3 and heads|exts<=r and ('PAGE','@VOLTS') not in r and ev.now['page']=='@WATER',r)
    ev.click(C,'FOLD','open'); r=rail(high); ck(f'low closed {high}',heads<=r and not exts&r)
    ev.click(C,'PAGE',None); r=rail(high); ck(f'low all {high}',exts<=r); ev.now['clock']+=1
ck('folds of a tall one stay',ev.now['sim'] and ev.now['open']); rail(1000)
ev.click(C,'PAGE','@WATER'); ev.click(C,'FOLD','sim'); ck('fold',not ev.now['sim']); ev._ease[('AT','FOLD','sim')]=0.0; ck('folded',('PAGE','@VOLTS') not in rail(1000)); ev.click(C,'FOLD','sim')
# tooltips in Blender itself
ck('tooltips',all(N.bl_rna.properties[n].description for n in ('particles','density','viscosity','frame_start')) and all(M.FlowPart.bl_rna.properties[n].description for n in ('volts','watts','psi','metal','opened')))
ck('own reactions',bpy.ops.flow_sim.chemistry.get_rna_type() is not None); ck('structure op',hasattr(bpy.types,'FLOW_SIM_OT_structure'))
print('BAD',bad)
