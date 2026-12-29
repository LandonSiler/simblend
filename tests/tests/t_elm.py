exec(open('/tmp/t/t_api.py').read().split('d=A.describe()')[0])
import importlib,math,time
D_='bl_ext.user_default.flow_sim.'; el=importlib.import_module(D_+'elements'); mt=importlib.import_module(D_+'matter'); cv=importlib.import_module(D_+'chem_view'); cw=importlib.import_module(D_+'chem_web'); ch=importlib.import_module(D_+'chemistry'); ho=importlib.import_module(D_+'holo'); cn=importlib.import_module(D_+'canvas')
# the table
ck('118',len(el.TABLE)==118 and [e.number for e in el.TABLE]==list(range(1,119)) and len(el.FIND)==118)
ck('places',len({(e.column,e.row) for e in el.TABLE})==118 and all(1<=e.column<=18 and 1<=e.row<=9 for e in el.TABLE))
ck('shells',all(sum(e.shells)==e.number for e in el.TABLE),[e.symbol for e in el.TABLE if sum(e.shells)!=e.number])
ck('weights',all(abs(el.FIND[s].weight-w)<.02 for s,w in ch.ATOMS.items()),[(s,w,el.FIND[s].weight) for s,w in ch.ATOMS.items() if abs(el.FIND[s].weight-w)>=.02])
ck('order',all(e.melts is None or e.boils is None or e.melts<=e.boils for e in el.TABLE))
ck('states',[e.symbol for e in el.TABLE if el.state(e)=='liquid' and not e.active]==['Br','Hg'] and {e.symbol for e in el.TABLE if el.state(e)=='gas'}=={'H','He','N','O','F','Ne','Cl','Ar','Kr','Xe','Rn'},[e.symbol for e in el.TABLE if el.state(e)=='liquid'])
ck('facts',all(len(el.facts(e))>=6 and e.text.endswith('.') and e.kind in el.KINDS for e in el.TABLE))
ck('find',el.find('iron').symbol=='Fe' and el.find(26).symbol=='Fe' and el.find('CO') is el.FIND['Co'] and el.find('xx') is None and el.find(0) is None and el.find(119) is None)
# both ways
for key in mt.CHEMICALS:
    for e,n in el.inside(key): ck('link '+key,key in el.holding(e.symbol) and n>0)
ck('salt',[(e.symbol,n) for e,n in el.inside('NaCl')]==[('Na',1),('Cl',1)] and 'NaCl' in el.holding('Na') and el.holding('Au')==[] and el.inside('Yeast')==[] and dict((e.symbol,n) for e,n in el.inside('Ca(OH)2'))=={'Ca':1,'O':2,'H':2})
# every web: no two on one place, none touches another group, each reaction once
worst=0
for key in cv.everything():
    t=time.perf_counter(); w=cw.Web('CHEM',key,cv.around); n=w.open((0,0),0); worst=max(worst,time.perf_counter()-t)
    made,used=cv.around(key); nums=sorted(c.number for c in w.cells.values() if c.kind=='REACTION')
    ck('web '+key,nums==sorted(r[0] for r in made+used),nums)
    for at,c in w.cells.items():
        for b in cw.beside(at):
            if b in w.cells and w.cells[b].number!=c.number: ck('apart '+key,False,(at,b))
        if c.kind=='CHEM' and c.source: ck('beside '+key,at in cw.beside(c.source))
ck('fast',worst<.25,worst)
w=cw.Web('CHEM','CuSO4',cv.around); w.open((0,0),0); a=dict(w.cells); at=next(p for p,c in a.items() if c.what=='Na2CO3'); w.open(at,1); ck('grows',len(w.cells)>len(a) and all(w.cells[p] is c for p,c in a.items()))
ck('chain',{(0,0),at}<=w.chain(at) and len(w.chain((0,0)))==len(a)); ck('closes',w.close()==(0,0) and set(w.cells)==set(a))
# drawing, in a picture of its own, and the way through the pages
C=bpy.context
def page(group,p,size=(1700,1000),t=3.0):
    if p is not False: cv.now['group']=group; cv.go(p)
    out=None
    for k in range(3):
        lay=[cn.Canvas(1.0) for _ in range(5)]; room=(196,0,*size)
        if cv.now['page'] is None: cv._home(*lay[:4],room,1.0)
        elif isinstance(cv.now['page'],int): cv._reaction(lay[0],lay[2],lay[1],lay[4],lay[3],cv.now['page'],room,1.0)
        else: cv._webpage(*lay[:4],cv.now['page'],room,1.0)
        cv.step(t); out=lay
    ck('drawn',all(len(l.tris)==len(l.tones) and len(l.ends)==len(l.end_tones) for l in out)); 
    bad=[v for l in out for v in l.tris[:]+l.ends if not (math.isfinite(v[0]) and math.isfinite(v[1]))]; ck('finite',not bad,(group,p))
    return out
for size in ((1700,1000),(900,500),(420,300)):
    for g_,p in (('ALL',None),('ALIVE',None),('KINDS',None),('NATURE',None),('TABLE',None),('ALL','CO2'),('ALL','Universal'),('TABLE',('ELEMENT','O')),('TABLE',('ELEMENT','Og')),('ALL',5),('ALL',60)): page(g_,p,size)
o=page('TABLE',None); ck('table spots',len({s[5] for l in o for s in l.spots if s[4]=='ELEMENT'})==118)
o=page('ALL',None); seen=set()
while True:
    seen|={s[5] for l in o for s in l.spots if s[4]=='CHEM'}
    if cv.now['scroll']>=cv.now['most']: break
    cv.now['scroll']=cv.now['goal']=min(cv.now['scroll']+500,cv.now['most']); o=page('ALL',False)
cv.now['scroll']=cv.now['goal']=0; ck('comb spots',seen==set(cv.everything()),len(seen))
o=page('ALL','NaCl'); el_=[s for l in o for s in l.spots if s[4]=='ELEMENT']; ck('to elements',{s[5] for s in el_}=={'Na','Cl'})
cv.now['back'].clear(); page('ALL',None); page('ALL','NaCl'); first=cv.now['web']
at=next(p for p,c in first.cells.items() if c.what=='AgCl'); n=len(first.cells); cv.click(C,'CELL',at); page(0,False); ck('same web',cv.now['web'] is first and cv.now['page']=='AgCl' and len(first.opened)==2)
at=next(p for p,c in first.cells.items() if c.kind=='REACTION'); cv.click(C,'CELL',at); page(0,False); ck('reaction',isinstance(cv.now['page'],int))
cv.click(C,'BACK',''); page(0,False); ck('back 1',cv.now['page']=='AgCl' and cv.now['web'] is first)
cv.click(C,'BACK',''); page(0,False); ck('back 2',cv.now['page']=='NaCl' and len(first.opened)==1 and len(first.cells)==n)
cv.click(C,'ELEMENT','Na'); ck('atom first',cv.now['page']==('ATOM','Na')); cv.click(C,'WEB',('ELEMENT','Na')); page(0,False); ck('element',cv.now['page']==('ELEMENT','Na') and {c.what for c in cv.now['web'].cells.values() if c.kind=='CHEM'}==set(el.holding('Na')))
at=next(p for p,c in cv.now['web'].cells.items() if c.what=='NaOH'); cv.click(C,'CELL',at); page(0,False); ck('element to chemical',cv.now['page']=='NaOH' and cv.now['web'].root==('CHEM','NaOH'))
cv.click(C,'BACK',''); page(0,False); ck('back 3',cv.now['page']==('ELEMENT','Na')); cv.click(C,'BACK',''); ck('back atom',cv.now['page']==('ATOM','Na')); cv.click(C,'BACK',''); page(0,False); ck('back 4',cv.now['page']=='NaCl')
cv.click(C,'BACK',''); ck('back 5',cv.now['page'] is None); cv.click(C,'BACK',''); ck('back 6',cv.now['page'] is None)
page('ALL','CO2'); 
for k in range(6):
    at=next((p for p,c in cv.now['web'].cells.items() if c.kind=='CHEM' and p not in cv.now['web'].opened and c.more>5),None)
    if at: cv.click(C,'CELL',at); page(0,False,t=.3); ck('bounded',len(cv.now['web'].cells)<330,len(cv.now['web'].cells))
C.window_manager.flow_guide_still=True
cv.now['glass']=None; cv.glass.clear(); page('ALL','NaCl',t=20); page(0,False,t=20); ck('still',cv.step(.03)==0,cv.step(.03)); C.window_manager.flow_guide_still=False; ck('idle slower',cv.step(.03)==15); page('ALL',None,t=20); ck('list rests',cv.step(.03)==0)
print('BAD',bad)
