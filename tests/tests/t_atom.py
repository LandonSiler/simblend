exec(open('/tmp/t/t_api.py').read().split('d=A.describe()')[0])
import importlib,math
D_='bl_ext.user_default.flow_sim.'; g=lambda n:importlib.import_module(D_+n)
el,mt,cv,cn,bo,cp=[g(n) for n in ('elements','matter','chem_view','canvas','bonds','chem_pages')]
C=bpy.context; F=el.FIND
# the numbers
T=bo.table(); ck('both ways',all(T[b][a]==v for a in T for b,v in T[a].items()))
ck('known',all(s in F for s in T) and all(0<v<1100 for r in T.values() for v in r.values()))
ck('handbook',[T[a][b] for a,b in (('H','H'),('O','O'),('N','N'),('F','F'),('H','F'),('Na','Cl'))],[T[a][b] for a,b in (('H','H'),('O','O'),('N','N'),('F','F'),('H','F'),('Na','Cl'))])
for (a,b),v in {('H','H'):436,('O','O'):498,('N','N'):945,('F','F'):159,('H','F'):570,('Na','Cl'):412,('C','O'):1076}.items(): ck('value '+a+b,abs(T[a][b]-v)<=2,T[a][b])
low=str.maketrans('₀₁₂₃₄₅₆₇₈₉','0123456789')
for a,b,f in (('Na','Cl','NaCl'),('Cl','Na','NaCl'),('Ca','Cl','CaCl2'),('Al','O','Al2O3'),('Mg','O','MgO'),('H','O','H2O'),('H','Cl','HCl')): ck('formula '+a+b,(bo.formula(F[a],F[b]) or '').translate(low)==f,bo.formula(F[a],F[b]))
for s,n in (('H',1),('He',2),('C',4),('O',6),('Cl',7),('Na',1),('Ca',2),('Ne',8)): ck('outer '+s,bo.outer(F[s])==n,bo.outer(F[s]))
ck('kinds',[bo.kind(F[a],F[b]) for a,b in (('Na','Cl'),('H','O'),('Cu','Zn'),('He','O'))]==['ION','SHARE','METAL','NONE'])
ck('hydrogen',any(b=='H' for b,_v in bo.partners('O')) and all(len(bo.partners(e.symbol))<=6 for e in el.TABLE))
ck('sorted',all([v for _b,v in bo.partners(e.symbol)]==sorted((v for _b,v in bo.partners(e.symbol)),reverse=True) for e in el.TABLE if e.symbol not in bo.partners(e.symbol)[-1:]) )
ck('texts',all(bo.ring(e) and bo.why(e) for e in el.TABLE) and all(bo.reason(e,F[b]) for e in el.TABLE for b,_v in bo.partners(e.symbol)))
# the menu holds each chemical and each reaction once
def names(gr):
    cv.now['group']=gr; return [k for *_x,rows in cv.bands() for k in rows]
allc=names('ALL'); ck('all once',len(allc)==len(set(allc)) and set(allc)==set(cv.everything()),(len(allc),len(cv.everything())))
subs=[k for gr,_n in cv.GROUPS if gr in cv.GROUP_TEXT and gr not in ('ALL',) for k in (names(gr) if gr in {cv.group_of(k) for k in allc} else [])]
ck('categories',sorted(subs)==sorted(allc),(len(subs),len(allc)))
# drawing
def page(p,size=(1700,1000),t=3.0,keep=False):
    if not keep: cv.go(p)
    f=cv.now['page']; out=None
    for k in range(2):
        lay=[cn.Canvas(1.0) for _ in range(4)]
        room=(214,0,*size); (cp.draw_ring if f[0]=='RING' else cp.draw_atom)(cv,*lay,f[1],room,1.0); cv.step(t); out=lay
    bad_=[v for l in out for v in l.tris[:]+l.ends if not (math.isfinite(v[0]) and math.isfinite(v[1]))]
    ck('finite',not bad_ and all(len(l.tris)==len(l.tones) and len(l.ends)==len(l.end_tones) for l in out),(p,size)); return out
def spots(o,a): return {s[5] for l in o for s in l.spots if s[4]==a}
for size in ((1700,1000),(1000,420),(420,300)):
    for key in cv.everything()+['H2O']: page(('RING',key),size)
    for e in el.TABLE:
        cp.atom['with']=None; page(('ATOM',e.symbol),size)
        for b,_v in bo.partners(e.symbol):
            cv.click(C,'BOND',b); page(None,size,keep=True); cv.click(C,'BOND',b)
for key in cv.everything():
    ck('ring '+key,spots(page(('RING',key)),'ELEMENT')>={e.symbol for e,_n in el.inside(key)[:6]})
o=page(('ATOM','O')); ck('bond rows',spots(o,'BOND')=={b for b,_v in bo.partners('O')}); ck('neighbors',spots(o,'ELEMENT')>={'N','F'},spots(o,'ELEMENT'))
# clicks
cv.click(C,'GROUP','ALL'); cv.click(C,'CHEM','NaCl'); ck('to ring',cv.now['page']==('RING','NaCl')); cv.click(C,'ELEMENT','Na'); ck('to atom',cv.now['page']==('ATOM','Na'))
cv.click(C,'BOND','Cl'); ck('bond',cp.atom['with']=='Cl'); cv.click(C,'BOND','Cl'); ck('bond off',cp.atom['with'] is None)
cv.click(C,'BACK',''); ck('back',cv.now['page']==('RING','NaCl')); cv.click(C,'WEB','NaCl'); ck('web',cv.now['page']=='NaCl'); cv.click(C,'BACK',''); cv.click(C,'BACK',''); ck('home',cv.now['page'] is None)
o=cv.now['open']; cv.click(C,'FOLD','KINDS' if 'KINDS' in cv.now['unfold'] else 'ALL'); ck('fold',cv.now['open']!=o or o is None)
cv.click(C,'GROUP','ATOM'); ck('viewer',cv.now['page'][0]=='ATOM'); cv.click(C,'GROUP','TABLE'); ck('table',cv.now['page'] is None and cv.now['group']=='TABLE')
for q,want in (('iron',('ATOM','Fe')),('NaCl',('RING','NaCl'))):
    bpy.ops.flow_sim.chemistry(page=q) if C.window else None
print('BAD',bad)
