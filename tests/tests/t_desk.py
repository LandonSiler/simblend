"""The sim windows: themes, the menu at the left, the home page, and where views open."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib,os,json,tempfile,glob
import numpy as np
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; T,TH,D,H,G,C_,SC,CP,HT,AD=[importlib.import_module(P+n) for n in 'theme theming desk home guide canvas scenery config_pages help_text added'.split()]
prefs=bpy.context.preferences.addons['bl_ext.user_default.flow_sim'].preferences
# ---- themes
a=np.random.default_rng(1).random((500,4)).astype('f'); ck('the first theme changes nothing',T.NONE.many(a) is a and T.NONE.one((.1,.2,.3)) ==(.1,.2,.3))
far=lambda a,b:max(abs(x-y) for x,y in zip(a,b))
for key,one in T.BUILT.items():
    if key=='HOLOGRAM': continue
    p=T.Paint(one); ck(key+' has its colors',all(far(p.one(T.FIRST[k]),one[k])<.02 for k in('paper','panel','ink','soft','accent','warm')),[(k,round(far(p.one(T.FIRST[k]),one[k]),3)) for k in('paper','panel','ink','soft','accent','warm')])
    ck(key+' text is readable',abs(T.light(one['ink'])-T.light(one['paper']))>.5 and abs(T.light(one['soft'])-T.light(one['paper']))>.3)
    q=p.many(np.array([(*T.FIRST['accent'],.4)],'f'))[0]; ck(key+' fast way is the same',far(q,(*one['accent'],.4))<.03,q)
full=[(.9,.2,.15),(.1,.65,.55),(.5,.42,.95),(.95,.62,.1)]; n=T.Paint(T.BUILT['NIGHT']); ck('colors of kinds keep their hue',all(np.argmax(n.one(c))==np.argmax(c) and max(n.one(c))-min(n.one(c))>.3 for c in full))
d=tempfile.mkdtemp(); f=os.path.join(d,'mine.json'); open(f,'w').write(T.text_of(T.BUILT['NIGHT'])); r=T.load(f); ck('written and read again',all(far(r[k],T.BUILT['NIGHT'][k])<.003 for k in T.COLORS) and r['name']=='Night Hologram')
def no(text,name='x.json'):
    q=os.path.join(d,name); open(q,'w').write(text)
    try: T.load(q); return False
    except T.ThemeError as e: return str(e)
ck('bad files are told',all([no('x'),no('[]'),no('{}'),no('{"paper":"#ffffff","ink":"#eeeeee"}'),no('{"paper":"red","ink":"#000000"}'),no('<a/>','x.xml'),no('<!DOCTYPE a [<!ENTITY b "c">]><a/>','x.xml'),no('{"paper":"#ffffff","ink":"#000000","sky":3}')]),no('{"paper":"red","ink":"#000000"}'))
open(f,'w').write('{"paper":"#201030","ink":"#ffffff"}'); r=T.load(f); ck('two colors are enough',r['name']=='Mine' and len(r['sky'])==3 and set(T.COLORS)<=set(r))
for x in glob.glob(os.path.join(bpy.utils.resource_path('LOCAL'),'scripts/presets/interface_theme/*.xml'))+glob.glob('/tmp/full/*/*/scripts/presets/interface_theme/*.xml'):
    r=T.load(x); ck('theme of Blender '+x[-40:],abs(T.light(r['ink'])-T.light(r['paper']))>.3 and ('Light' not in x or T.light(r['paper'])>.6) and ('Dark' not in x or T.light(r['paper'])<.45),r['name'])
ck('follows Blender',T.FOLLOW in TH.every() and TH.chosen()=='HOLOGRAM'); TH.choose('NIGHT'); ck('chosen',T.now['paint'].dark and prefs.theme=='NIGHT')
key=TH.add(f); TH.choose(key); ck('own one is kept',key in TH.every() and T.now['paint'].theme['name']=='Mine',key); bpy.ops.flow_sim.theme_save('EXEC_DEFAULT',filepath=f); ck('saved',json.load(open(f))['name']=='Mine'); bpy.ops.flow_sim.theme_remove('EXEC_DEFAULT'); ck('removed',TH.chosen()=='HOLOGRAM' and key not in TH.every() and T.now['paint'] is T.NONE)
TH.choose('BLENDER'); ck('Blender colors',T.now['paint'].theme['name']=='Follow Blender'); TH.choose('HOLOGRAM')
# ---- the menu
ck('every view has an editor',len({D.editor_of(r[0]) for r in D.ITEMS})==len(D.ITEMS) and {D.editor_of(r[0]) for r in D.ITEMS}==G.own()|{G.nodes.TREE,G.SCOPE})
ck('every operator is there',all(hasattr(bpy.types,'FLOW_SIM_OT_'+r[3].split('.')[1]) for r in D.ITEMS) and all(r[2] in C_.ICONS for r in D.ITEMS))
ck('in the background the views stay in the editors',D.inline() and prefs.inline is False)
class R: pass
for w,h in((1800,970),(900,560),(620,430),(560,300),(320,240)):
    for wide in(True,False):
        for ed in(D.editor_of('SCHEMATIC'),D.editor_of('HOME')):
            reg=R(); reg.width,reg.height=w,h; reg.as_pointer=lambda:1; pen=C_.Canvas(1.); D.lay(pen,reg,ed,wide,1.); s=pen.spots; go=[q for q in s if q[4]=='GO']; tool=[q for q in s if q[4]=='TOOL']
            ck(f'menu {w}x{h} {wide}',len(go)==len(D.ITEMS) and len(tool)==5 and min(q[1] for q in s)>=0 and max(q[2] for q in s)<=(D.OPEN if wide else D.THIN) and min(q[1] for q in go)>=max(q[3] for q in tool)-1 and min(q[3]-q[1] for q in go)>8,round(min(q[3]-q[1] for q in go),1)) if ed==D.editor_of('HOME') else None
# ---- home
scene=bpy.context.scene
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
ck('empty',H.state(scene)==((0,0,0,0),'',False),H.state(scene)); ck('a card for each field',len(H.start.CARDS)==len(H.FIELDS)==len(H.OPENED)==4 and [CP.PAGES[k][0] for k,_ in H.FIELDS]==[c[0] for c in H.start.CARDS])
H.now.update(opened=-9.,clock=5.)
for w,h in((1600,970),(840,560),(560,430),(330,300)):
    for many in((0,0,0,0),(12,3,1,140)):
        pen=C_.Canvas(1.); hi=H.lay(pen,(54,0,54+w,h),1.,(many,'Live. Press Play, or Space, to watch it run',False)); s=pen.spots; x=[q[0] for q in s]+[q[2] for q in s]; t=[q for q in pen.texts if q[0]+pen.wide(q[2],q[3])>54+w+1]
        ck(f'home {w}x{h} {many[0]}',min(x)>=54 and max(x)<=54+w and not t and {q[4] for q in s}>={'CARD','VIEW','LINK'} and hi>300,[q[2] for q in t][:3])
H.now['mark']=H.state(scene); H.build(1) if hasattr(bpy.context,'screen') and bpy.context.screen else bpy.ops.flow_sim.example(kind='WATER'); ck('it is built',H.state(scene)[0][1]>3,H.state(scene))
# ---- settings
ck('its page',[p[0] for p in CP.plans(CP.THEME)]==['Colors','Background','Windows'] and all(k in HT.SETTINGS for k in('inline','scenery','scenery_moves','scenery_grid','scenery_network')))
print('BAD',bad)
