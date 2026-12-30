import sys,bpy,importlib
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; M=importlib.import_module(P); I=lambda n: importlib.import_module(P+'.'+n)
W,V,G,B,X,D,E,F,T=map(I,('views','loads_view','guide','bench_view','chem_view','modules_view','extend_view','forms','field')); bad=0
def ok(n,c,*a):
    global bad
    print('  ok ' if c else ' BAD ',n,*a); bad+=not c
C=bpy.context; S=C.scene
win=C.window_manager.windows[0]; areas=list(win.screen.areas)[:3]
def turn(a,kind): a.type='NODE_EDITOR'; a.spaces.active.tree_type=kind
a,b,c=areas
for x in (a,b,c): turn(x,V.EDITOR)
def inn(area,f,*r):
    with C.temp_override(window=win,area=area,region=next(q for q in area.regions if q.type=='WINDOW')): return f(*r)
ok('three views',len(V.places())==3)
W.enter(a); inn(a,V.click,bpy.context,'VIEW','RESULT')
W.enter(b); ok('second begins as a copy',V.now['view']=='RESULT'); inn(b,V.click,bpy.context,'VIEW','NEW')
V.now.update(goal=80.0,scroll=80.0,most=500.0,pick=('X','y'))
W.enter(a); ok('first kept its page',V.now['view']=='RESULT' and V.now['goal']==0 and V.now['pick'] is None,V.now['view'])
W.enter(b); ok('second kept its page',V.now['view']=='NEW' and V.now['scroll']==80 and V.now['pick'])
W.enter(c); ok('third: no pick',V.now['pick'] is None and V.now['view']=='NEW')
# a drawing or a timer doesn't move the mouse's view
k=W.key(); seen=[]
def look(area): seen.append((W.key(),V.now['view'])); return 1
W.each(V.places(),look); ok('each',len({s[0] for s in seen})==3 and [s[1] for s in seen].count('RESULT')==1,seen); ok('and back',W.key()==k)
inn(a,W.here(lambda: seen.append(V.now['view']))); ok('drawing',seen[-1]=='RESULT' and W.key()==k)
for f in (V._animate,): ok('timer',f() is not None and W.key()==k)
# the simulation is shared
W.enter(a); S.flow_loads.metric=not S.flow_loads.metric; m=S.flow_loads.metric; W.enter(b); ok('shared settings',S.flow_loads.metric==m); inn(b,V.click,bpy.context,'MAKE','W8')
r=M.loads.work(S); W.enter(a); ok('same result in both',M.loads.work(S) is not None and r.ok)
# lights, laid parts
W.enter(a); V._ease['q']=1.0; W.enter(b); ok('own lights','q' not in V._ease); W.enter(a); ok('kept lights',V._ease['q']==1.0)
# typing
W.enter(a); key=next((k for k in ('SETUP',)),None); own=V.form
f=next(p.identifier for p in S.flow_loads.bl_rna.properties if p.type=='FLOAT' and not p.is_readonly)
what=next(((k,f) for k in ('ALL',) if own.own(k) is not None and hasattr(own.own(k),f)),None); print('  field',what)
if what:
    old=getattr(own.own(what[0]),f); own.write(what); T.now['text']=str(round(old+1,2)); W.enter(b); own.leave(); ok('leaving another view keeps typing',T.now['key'] is not None); W.enter(a); own.leave(); ok('own view ends it',T.now['key'] is None and abs(getattr(own.own(what[0]),f)-old)>.5,getattr(own.own(what[0]),f),old)
# every tab
def two(mod,kind,k,p,q):
    turn(a,kind); turn(b,kind); W.enter(a); mod.now[k]=p; W.enter(b); mod.now[k]=q; W.enter(a); r=mod.now[k]==p; W.enter(b); ok(kind+' apart',r and mod.now[k]==q)
two(G,G.EDITOR,'chapter','ALL','POWER'); two(B,B.EDITOR,'x',3.0,9.0); two(X,X.EDITOR,'page',None,'WATER'); two(D,D.EDITOR,'scroll',1.0,5.0); two(E,E.EDITOR,'open',True,False)
turn(a,B.EDITOR); turn(b,B.EDITOR)
W.enter(a); B.now['mouse']=(1,1); W.enter(b); B.away(); W.enter(a); ok('mouse gone in all',B.now['mouse'] is None)
B.now.all(zoom=0.0); ok('fit in all',all(d['zoom']==0.0 for d in B.now.kept.values()))
# drawing over: a module dragged from one view is known in the others
turn(a,D.EDITOR); turn(b,D.EDITOR); W.enter(a); D.now['drag']={'key':'?','moving':True,'region':None,'at':(0,0),'text':''}; W.enter(b); ok('drag not copied',D.now['drag'] is None)
D.draw_drag(); W.enter(a); D.now['drag']=None
# a view that is gone
gone=W.key(); c.type='VIEW_3D'; n=len(V.now.kept); W._go(12345); ok('pruned',len(V.now.kept)<=n+1 and gone in V.now.kept,len(V.now.kept)); W.back(999); ok('unknown key ignored',W.key()==12345); W.enter(a)
for name,mod in (('chem',X),('ext',E),('mod',D),('guide',G),('loads',V)):
    turn(a,mod.EDITOR); turn(b,mod.EDITOR)
    try: ok(name+' timer',mod._animate() is not None)
    except Exception as e: ok(name+' timer',False,repr(e))
W.reset(); ok('reset',W.key()==0 and len(V.now.kept)==1); W.enter(a); W.enter(b); ok('again',len(V.now.kept)==2)
bpy.ops.wm.read_factory_settings(use_empty=False); print('BAD',bad)
