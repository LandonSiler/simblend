import bpy,sys,importlib,re
Z=sys.argv[-1]
bpy.ops.extensions.package_install_files(filepath=Z,repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); g=M.guide; T=M.guide_text if hasattr(M,'guide_text') else g.guide_text; tg=M.tags
bad=0
def ok(c,t):
    global bad
    if not c: bad+=1; print('FAIL',t)
import types
D=g.datasheets if hasattr(g,'datasheets') else importlib.import_module(M.__name__+'.datasheets'); P=importlib.import_module(M.__name__+'.pinout')
B=importlib.import_module(M.__name__+'.bench'); BO=importlib.import_module(M.__name__+'.boards')
base={r[0] for r in M.ROLES}-{'NONE'}; roles=set(T.PAGES)
ok(base<=roles,'all roles'); ok(set(D.SHEETS)==roles,('sheets',set(D.SHEETS)^roles)); print(len(roles),'pages')
for kind in B.KINDS:
    for board in (BO.BOARDS if kind=='CONTROLLER' else ('UNO',)):
        page=T.page_of(kind,board); ok(page in roles,(kind,board,page))
        if kind in ('WIRE','CONTROLLER','BOARD'): continue
        place=types.SimpleNamespace(x=0,y=0,x2=4,y2=0,turn=0,board='UNO')
        n=len(B.legs_of(kind,place)); m=len(P.marks(kind)); ok(n==m,(kind,'legs',n,'marks',m))
        ok(P.rows(page),(kind,'no rows'))
for r in roles:
    sh=D.SHEETS[r]; ok(sh.specs and all(len(x)==2 for x in sh.specs),(r,'specs'))
    for x in (sh.part,sh.here,sh.maker,*(y for pair in sh.specs for y in pair)): ok('—' not in str(x),(r,x))

ok(set(g.ORDER)==roles and len(g.ORDER)==len(roles),'order'); ok(set(T.PAGES)==roles,'pages'); ok(set(T.SYMBOLS)==roles,'symbols')
for r,p in T.PAGES.items():
    for k in p.settings: ok(r not in M.FIELDS or k in M.FIELDS[r],(r,k)); ok(g._field(r,k),(r,k))
    ok(all(q in roles and q!=r for q in p.related),(r,'related')); ok(2<=len(p.caveats)<=4 or r=='x',(r,len(p.caveats)))
    s=g._shape(r); ok(len(s[0])and abs(max((s[0]**2).sum(1))-1)<.01,(r,'shape'))
    for t in (p.line,p.what,p.niche,*p.uses,*p.caveats,*p.settings.values()): ok('—' not in t and t[0].isupper() or t[0].isdigit(),(r,t))
for q,want in (('dim',{'PWM'}),('heat',{'RESISTOR'}),('zzz',set())):
    bpy.context.window_manager.flow_guide_search=q; got=set(g.shown()); print(q,got); ok(want<=got,(q,got))
bpy.context.window_manager.flow_guide_search=''
S=bpy.context.scene; t=S.flow_net.tags
ok(not tg.differs(t,tg.every()['Cards']),'default')
for n in tg.PRESETS:
    bpy.ops.flow_sim.tag_style(name=n); ok(t.style==n and not tg.differs(t,tg.PRESETS[n]),n); ok(set(tg.PRESETS[n])<=set(tg.DEFAULTS),n)
t.corners=22; ok(tg.differs(t,tg.PRESETS[t.style]),'changed')
bpy.ops.flow_sim.tag_save(name='Mine'); ok('Mine' in tg.every() and t.style=='Mine' and not tg.differs(t,tg.every()['Mine']),'save')
bpy.ops.flow_sim.tag_style(name='Neon'); bpy.ops.flow_sim.tag_style(name='Mine'); ok(t.corners==22,'load')
bpy.ops.flow_sim.tag_remove(); ok('Mine' not in tg.every() and t.style=='Cards','remove')
for line,k in (('120 V DC','VOLTS'),('7.3 A','AMPS'),('873 W','WATTS'),('2.66 W lost','HEAT'),('12 J','STORE'),('50 psi','FLUID'),('3.1 gpm','FLUID'),('12 gal','FLUID'),('4 mV ripple','VOLTS')):
    ok(tg.kind_of(line)[0]==k,(line,tg.kind_of(line)))
# every line that any example shows
seen={}
for kind in M.examples.BUILD:
    bpy.ops.wm.read_homefile(use_empty=True)
    try: bpy.ops.flow_sim.example(kind=kind); S=bpy.context.scene; bpy.ops.flow_sim.run(); S.frame_set(50)
    except Exception as e: print(kind,e); continue
    for o in M.model.parts_in(S):
        for l in M.readout(bpy.context,o): seen.setdefault(re.sub(r'[\d.,]+','#',l),(l,tg.kind_of(l),tg.pieces(l)))
for k,v in seen.items(): print(v)
print('BAD',bad)
