exec(open('/tmp/t/t_api.py').read().split('d=A.describe()')[0])
import importlib,math
D_='bl_ext.user_default.flow_sim'; g=lambda n:importlib.import_module(D_+'.'+n); M=importlib.import_module(D_)
cp,ev,cv,mv,cn,fo,pk=[g(n) for n in ('config_pages','extend_view','chem_view','modules_view','canvas','forms','packs')]
C=bpy.context; S=C.scene; N=S.flow_net
class Reg: x=y=0; width=1700; height=1000
def spots(l): return {(s[4],s[5]) for c in l for s in c.spots}
def draw(key,size=(1700,1000)):
    ev.go(key); ev.now['clock']+=3
    lay=[cn.Canvas(1.0) for _ in range(4)]; ev._detail(*lay,ev._find(key),(246,0,*size),Reg,1.0)
    vals=[v for l in lay for v in l.tris[:]+l.ends]; ck('finite '+key,all(math.isfinite(v[0]) and math.isfinite(v[1]) for v in vals),size); return lay
# one category, three short panels, in both editors
cats={c.bl_category for c in M.CLASSES if issubclass(c,bpy.types.Panel) and getattr(c,'bl_space_type','')=='VIEW_3D'}; ck('one category',cats=={'Sim'},cats)
ck('panels',[c.bl_label for c in M.CLASSES if issubclass(c,bpy.types.Panel) and c.bl_space_type=='VIEW_3D']==['Simulation','Selected Part','Look'])
# every setting that was in the sidebar has a place
def names(key): return {(one[2] if len(one)>2 else key,one[1]) for *_x,rows in cp.plans(key) for one in rows if one[0] in('SET','SLIDE')}
N.run_length='FIT'; N.liquid='CUSTOM'; got={n for p in ('@SIM','@LINKS','@VOLTS','@WATER','@CHEM','@EXACT') for _k,n in names(p)}
want={'live','connect','follow','mend','frame_start','length','time_scale','run_length','fit_most','record_inputs','liquid','density','viscosity','live_accuracy','detail','particles','memory','substeps','chem_steps','touch_distance','contact_ohms','suggest','auto_mesh'}
ck('simulation all',want<=got,want-got); N.run_length='ENDLESS'; N.liquid='WATER'
got=set()
for look,page in ((N.look,'@FLUID'),(N.power_look,'@POWER')):
    for a in ('NONE','DOTS','LIQUID','BLOCKS'):
        for b in ('NONE','STREAKS','ARROWS','LIGHTNING','WAVES'):
            look.contents,look.movers,look.tint=a,b,.5; got|={n for _k,n in names(page)}
            for *_x,rows in cp.plans(page): got|={o[3][1] for r in rows if r[0]=='CHIPS' for o in r[2] if o[2]=='PICK'}
    draw(page)
props={p.identifier for p in N.look.bl_rna.properties}-{'rna_type','name','style','gallery'}; ck('look all',props<=got,props-got)
got={n for _k,n in names('@LABELS')}; props={p.identifier for p in N.tags.bl_rna.properties}-{'rna_type','name','style'}
ck('labels all',props<=got,props-got); ck('display all',{'show_labels','see_through','show_field','show_particles','show_ground','charge_bar','charge_text','charge_model'}<=got)
# parts: every role, every size
def part(role):
    bpy.ops.mesh.primitive_cube_add(); o=C.object; o.flow_part.role=role; return o
for role,label,_t in M.ROLES:
    if role=='MCU': continue
    o=part(role); lay=draw('@PART'); got={n for _k,n in names('@PART')}
    if role!='NONE': ck('part all '+role,set(M.fields(o.flow_part,M.FIELDS))<=got|{'sunlight'},set(M.fields(o.flow_part,M.FIELDS))-got)
    ck('side '+role,set(cp.SIDE.get(role,()))<=set(M.FIELDS.get(role,()))); draw('@PART',(700,400))
    bpy.data.objects.remove(o)
draw('@PART'); ck('none',cp.plans('@PART')[0][0]=='Nothing selected')
# rows of a tank
t=part('TANK'); k='@PART:'+t.name
for a,b in (('CONTENT','contents'),('SOURCE','sources'),('LINK','links')):
    n=len(getattr(t.flow_part,b)); ev.click(C,'DO',('','',"flow_sim.edit_list",(('index',-1),('kind',a)),'')); ck('add '+a,len(getattr(t.flow_part,b))==n+1)
lay=draw('@PART',(1700,2600)); ck('row spots',('WRITE',(f'CONTENT:0:{t.name}','name')) in spots(lay) and ('NATIVE',(f'LINK:0:{t.name}','target')) in spots(lay) and ('PICK',(f'SOURCE:0:{t.name}','kind','PERCENT')) in spots(lay),[s for s in spots(lay) if 'SOURCE' in str(s)])
ev.form.put(f'CONTENT:0:{t.name}','name','NaCl'); ev.form.put(f'CONTENT:0:{t.name}','grams','12,5'); ck('typed',t.flow_part.contents[0].name=='NaCl' and t.flow_part.contents[0].grams==12.5)
ev.click(C,'PICK',(f'SOURCE:0:{t.name}','kind','PERCENT')); ck('unit',t.flow_part.sources[0].kind=='PERCENT')
ev.click(C,'DO',('','',"flow_sim.edit_list",(('index',0),('kind','CONTENT')),'')); ck('removed',len(t.flow_part.contents)==0 and cp.own(f'CONTENT:0:{t.name}') is None)
ev.click(C,'PICK',(k,'role','SUPPLY')); ck('role',t.flow_part.role=='SUPPLY'); ev.click(C,'FLIP',('@LINKS','follow')); ck('switch',not N.follow); ev.click(C,'FLIP',('@LINKS','follow'))
ev.click(C,'NUDGE',('@SIM','time_scale',1)); ck('step',N.time_scale==2,N.time_scale); N.time_scale=1
# sliders
lay=draw('@FLUID'); s=next(s for c in lay for s in c.spots if s[4]=='SLIDE' and s[5]==('@FLUID','speed')); ev.form.slide(s[5],s[:4],s[2]-7,1.0); ck('slider end',abs(N.look.speed-3)<1e-3,N.look.speed); ev.form.slide(s[5],s[:4],-999,1.0); ck('slider start',N.look.speed==0)
ev.click(C,'STYLE',('FLUID',list(g('styles').every('FLUID'))[1])); ck('style',N.look.style==list(g('styles').every('FLUID'))[1]); ev.click(C,'TAGS','Neon'); ck('label style',N.tags.style=='Neon')
# menu: folds, pages, extensions
for w in (300,420,1000):
    sp=set()
    for at in range(0,400,40): ev.now['rail']=at; c=cn.Canvas(1.0); ev._rail(c,0,0,246,w,1.0); sp|={(s[4],s[5]) for s in c.spots}
    ck(f'menu {w}',{('PAGE',k) for k in (cp.PAGES if w>900 else ('@SIM','@PART'))}|{('PAGE','updates'),('PAGE',None)}<=sp,sp)
ev.click(C,'FOLD','look'); ck('fold',not ev.now['look']); ev.click(C,'FOLD','look')
for key in ('@SIM','updates',None): ev.click(C,'PAGE',key); ck(f'page {key}',ev.now['page']==key)
ck('part button',bpy.ops.flow_sim.part_settings.get_rna_type().name=='All Settings')
# my reactions
cv.click(C,'GROUP','MINE'); ck('mine',cv._place()=='MINE'); n=len(N.reactions); cv.click(C,'DO',('','',"flow_sim.edit_list",(('index',-1),('kind','REACTION')),'')); ck('reaction added',len(N.reactions)==n+1)
def mine(size=(1700,1000)):
    lay=[cn.Canvas(1.0) for _ in range(3)]; cv.now['clock']+=3; cv._mine(*lay,(214,0,*size),Reg,1.0); return spots(lay)
cv.form.put(f'REACTION:{n}','equation','no arrow'); ck('fault told',any(r[0]=='WARN' for *_x,rows in cp.reactions() for r in rows)); cv.form.put(f'REACTION:{n}','equation','HCl + NaOH -> NaCl + H2O'); ck('fine',not any(r[0]=='WARN' for *_x,rows in cp.reactions() for r in rows))
sp=mine(); ck('equation spot',('WRITE',(f'REACTION:{n}','equation')) in sp); mine((800,400)); cv.click(C,'FLIP',(f'REACTION:{n}','instant')); cv.step(.1); ck('instant',N.reactions[n].instant)
cv.click(C,'DO',('','',"flow_sim.edit_list",(('index',n),('kind','REACTION')),'')); ck('reaction gone',len(N.reactions)==n); cv.click(C,'GROUP','TABLE')
# example scenes
mv.click(C,'CHAPTER','EXAMPLES'); lay=[cn.Canvas(1.0) for _ in range(3)]; mv.now['clock']+=3; mv._home(*lay,(196,0,1700,1000),1.0); ck('examples',{s[5] for l in lay for s in l.spots if s[4]=='EXAMPLE'}=={r[0] for r in mv._scenes()} and len(mv._scenes())>=7)
ck('told',all(r[2] for r in mv._scenes())); n=len(S.objects); mv.click(C,'EXAMPLE','WATER'); ck('built',len(S.objects)>n+3,mv.now['note']); mv.click(C,'CHAPTER','ALL')
for key in cp.PAGES: draw(key); draw(key,(900,420))
lv=g('loads_view'); bpy.ops.object.select_all(action='DESELECT')
two=[part('NONE') for _ in range(2)]
for o in two: o.select_set(True); C.view_layer.objects.active=o; o.flow_load.use='BEAM'
two[1].flow_load.pinned=True; two[0].flow_load.pinned=False; lv.click(C,'SAME',''); ck('same for all selected',two[0].flow_load.pinned)
ck('same button',"'SAME'" in repr(lv._plans(C)) if hasattr(lv,'_plans') else True)
ev.go('@SIM')
print('BAD',bad)
