import sys,bpy,importlib
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; M=importlib.import_module(P); I=lambda n: importlib.import_module(P+'.'+n)
A,X,K,CP,W,F,R,MT=map(I,('api','chem_view','chem_part','config_pages','views','field','reactor','matter')); bad=0
def ok(n,c,*a):
    global bad
    print('  ok ' if c else ' BAD ',n,*a); bad+=not c
C=bpy.context; S=C.scene; near=lambda a,b,t:abs(a-b)<=t
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
win=C.window_manager.windows[0]; area=win.screen.areas[0]; area.type='NODE_EDITOR'; area.spaces.active.tree_type=X.EDITOR
def inn(f,*r,**k):
    with C.temp_override(window=win,area=area,region=next(q for q in area.regions if q.type=='WINDOW')): return f(*r,**k)
W.enter(area)
def pick(n):
    for o in S.objects: o.select_set(False)
    C.view_layer.objects.active=None
    if n: K.select(C,n)
pick(None); ok('nothing selected',K.vessel(CP.selected()) is None and K.mark()[1]==0)
m=A.add_module('Neutralizer'); acid,base,mixt=(S.objects[n] for n in ('Acid Tank','Base Tank','Mixing Tank'))
# before it runs
S.flow_net.live=False
f=K.read(acid); sp={k:(n,g) for k,n,g in K.species(f)}
ok('acid start: not run, pH about 1.1',not f['ran'] and near(f['ph'],1.1,.05),f['ph'])
ok('0.1 mol/L of H+ and Cl-',near(sp['H+'][0],.1,.003) and near(sp['Cl-'][0],.1,.002) and near(sp['Cl-'][1],3.545,.02),sp)
f=K.read(base); sp={k:n for k,n,g in K.species(f)}; ok('base start',near(f['ph'],13.06,.04) and near(sp['OH-'],.1,.003) and near(sp['Na+'],.1,.002),f['ph'],sp)
# the charges cancel out, for something harder
bad0=bad
for name,cont in (('acetate',{'CH3COOH':3,'NaHCO3':2}),('phosphate',{'Na3PO4':2,'HCl':.5,'NH4Cl':1}),('copper',{'CuSO4':5})):
    t=X.make_tank(C,cont,name); f=K.read(t); rows=K.species(f); q=sum(n*(1 if k=='H+' else -1 if k=='OH-' else MT.ONES.get(k,0)) for k,n,g in rows if n is not None)
    ok('charges of '+name,abs(q)<3e-4,round(q,6),[(k,round(n,5)) for k,n,_g in rows])
    s=R.sample(cont,0.05); ok('pH as in the simulation',near(f['ph'],s['ph_before'],.01),f['ph'])
for n in ('acetate','phosphate','copper'): bpy.data.objects.remove(bpy.data.objects[n])
# calculated
S.flow_net.length=12; S.flow_net.time_scale=20
r=bpy.ops.flow_sim.run(); print(r,S.flow_net.fluid_field)
S.frame_set(200); f=K.read(mixt); sp={k:n for k,n,g in K.species(f)}
ok('mixing tank: result, sodium and chloride',f['ran'] and sp['Na+']>.01 and sp['Cl-']>.01 and f['fill']>.05,f['ph'],f['fill'],sp)
here=K.ingredients(mixt,f); ok('came from both',set(here)=={'HCl','NaOH'},here)
eq=[X.links()[k][0][0] for k in K.reactions(here)]; ok('neutralization is named',any('HCl' in e and 'NaOH' in e for e in eq),eq)
f=K.read(acid); ok('acid tank has only acid',K.ingredients(acid,f)==['HCl'] and not K.reactions(['HCl']))
f=K.read(S.objects['Mixing Pipe']); ok('pipe',f['ran'] and f['ph'] is not None and len(K.species(f))>1,f['ph'])
a=K.mark if pick('Mixing Tank') is None else 0
m1=K.mark(); S.frame_set(20); ok('another frame is another page',K.mark()!=m1)
# settings
inn(X.click,C,'GROUP','PART'); ok('page',X.now['group']=='PART' and X.now['page'] is None and X._place()=='PART')
inn(X.click,C,'SELECT','Acid Tank'); ok('select by a click',C.view_layer.objects.active==acid and acid.select_get() and not mixt.select_get())
key=f"CONTENT:0:{acid.name}"; X.form.put(key,'grams','7.3'); ok('amount changed',near(acid.flow_part.contents[0].grams,7.3,1e-5))
m1=K.mark(); pl=K._settings(acid,acid); ok('panels',[p[0] for p in pl][:2]==['What goes in','Conditions'],[p[0] for p in pl])
do=next(l for l in pl[0][4] if l[0]=='BUTTON'); what=('NET',do[1],do[2],tuple(sorted(do[3].items())),do[4])
inn(X.click,C,'DO',what); ok('row added',len(acid.flow_part.contents)==2 and K.mark()!=m1)
row=[l for l in K._settings(acid,acid)[0][4] if l[0]=='ROW'][1]; inn(X.click,C,'DO',("","",row[3][0],tuple(sorted(row[3][1].items())),"")); ok('row removed',len(acid.flow_part.contents)==1)
X.form.put(f"{CP.PART}:Acid Tank",'celsius','30'); ok('temperature',acid.flow_part.celsius==30)
# by the buttons elsewhere
inn(X.go,'HCl'); ok('operator',inn(bpy.ops.flow_sim.chemistry,page='@PART')=={'FINISHED'} and X.now['group']=='PART' and X.now['page'] is None)
ok('sim config leads here',any(l[0]=='BUTTON' and l[2]=='flow_sim.chemistry' and l[3].get('page')=='@PART' for p in CP.plans(CP.PART) for l in p[4]))
# electrodes: the water of their tank
cell=X.make_cell(C,next(k for k,(one,_l,_r) in enumerate(X.links()) if one[2]=='CELL')); e=next(o for o in S.objects if o.flow_part.role=='CELL'); e.flow_part.watch=cell
ok('electrodes show their tank',K.vessel(e)==cell and K._settings(e,cell)[0][0]==e.name)
ok('others hold nothing',K.vessel(next(o for o in S.objects if o.flow_part.role=='GENERATOR')) is None)
# without the library
S.flow_net.chem_library=False; S.flow_net.fluid_field and None
t=X.make_tank(C,{'NaCl':5},'plain'); f=K.read(t); ok('library off',K.species(f)[0][0]=='NaCl' and f['ph'] is None and K._settings(t,t)[0][0]=='The library is off',K.species(f)); S.flow_net.chem_library=True
for n in ('X','unknown stuff'): t.flow_part.contents.add().name=n
f=K.read(t); ok('unknown names',f['ph'] is not None and len(K.species(f))>=3,K.species(f))
K.mark(); t.flow_part.contents.clear(); K.mark()
# every ready-made module with fluid
for r_ in A.modules():
    if not r_['key'].startswith('OWN') and 'FLUID' in str(r_['kinds']).upper():
        for o in list(bpy.data.objects): bpy.data.objects.remove(o)
        A.add_module(r_['key'])
        for o in K.others(S):
            pick(o.name); K.mark(); f=K.read(o); K.species(f); K.reactions(K.ingredients(o,f))
print('BAD',bad)
