"""The keys of the Schematic: one per option, none twice, and what they do."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib,re,inspect
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; K,V,G,GT,MO=[importlib.import_module(P+n) for n in 'schematic_keys schematic_view guide guide_text model'.split()]
rows=K.rows(); had=[(k,tuple(m)) for k,_a,m in rows]; ck('no key twice',len(had)==len(set(had)),len(had))
every={a for _h,some in K.KEYS for a,_t,_k in some}; src=inspect.getsource(V.FLOW_OT_schematic_key.invoke); ck('each has a key and does something',every=={a for _k,a,_m in rows} and all(f"'{a}'" in src for a in every),[a for a in every if f"'{a}'" not in src])
ck('no key of the wheel or view taken',not {'WHEELUPMOUSE','MIDDLEMOUSE','NUMPAD_PLUS','NUMPAD_MINUS','SPACE'}&{k for k,*_ in rows})
buttons={'PARTS','LOCK','SNAP','SET','KEYS','ARRANGE','MODE','TURN','SETTINGS','READ','DELETE','SMOOTH','STRAIGHT','SQUARE','FIX'}|{t[0] for t in V.TOOLS if t[0]!='SELECT'}|{'TOP','FRONT','SIDE'}; ck('every button has one',buttons<=every and all(K.words(a) for a in every),buttons-every); ck('all buttons counted',V.PANEL-buttons-{'NOTHING','GROUP','KIND','TOOL','PLANE','CHOOSE','EXAMPLE'}==set(),V.PANEL-buttons)
ck('words',K.words('ADD')=='Shift + A' and K.words('TOP')=='Numpad 7 or 7' and K.words('NONE')=='Alt + A',K.words('ADD'),K.words('TOP'))
a=K._adding(V.GROUPS,''); ck('menu has all parts',{i[3] for _h,r in a for i in r}=={r for g in V.GROUPS for r in g[4]} and all(i[3] in GT.PAGES for _h,r in a for i in r),sum(len(r) for _h,r in a))
ck('search',[i[3] for _h,r in K._adding(V.GROUPS,'Mot') for i in r]==['MOTOR'] and {i[3] for _h,r in K._adding(V.GROUPS,'fluid') for i in r}>={'PIPE','TANK'} and not K._adding(V.GROUPS,'qqq'))
# the drawing of both cards, large and small, stays inside
class Pen(V.Canvas): pass
for w,h in((1700,650),(950,400),(700,230)):
    for kind in('ADD','KEYS'):
        pen=V.Canvas(1.); K.draw(pen,(0,0,w,h),1.,dict(kind=kind,title='Add a Part',at=(w*.7,h*.5),text='',pick=None,rows=a)); s=pen.spots; box=(min(q[0] for q in s),min(q[1] for q in s),max(q[2] for q in s),max(q[3] for q in s)); ck(f'{kind} card in {w} x {h}',box[0]>=0 and box[1]>=0 and box[2]<=w and box[3]<=h,[round(v) for v in box])
print('BAD',bad)
