exec(open('/tmp/t/t_api.py').read().split("\n")[0])
import os, json
from importlib import import_module as im
D=im(M.__name__+'.defaults'); tags=im(M.__name__+'.tags'); cp=im(M.__name__+'.config_pages'); mods=im(M.__name__+'.modules'); L=M.live; bad=0
def ck(n,ok,more=''):
    global bad
    bad+=not ok; print('ok ' if ok else 'BAD',n,more if not ok else '')
if os.path.exists(D._path()): os.remove(D._path())
D._cache['stamp']=None
new=lambda:(bpy.ops.wm.read_homefile(use_empty=False,use_factory_startup=False),bpy.context.scene.flow_net)[1]
new(); n=bpy.context.scene.flow_net
for k in D.KINDS: ck('original '+k,D.is_default(n,k) and k not in D.chosen()); ck('page tells',"original one" in cp._default(k)[4][0][1],cp._default(k)[4])
tags.use(n.tags,'Hologram'); n.show_ground=not n.show_ground; g=n.show_ground
ck('differs',not D.is_default(n,'LABELS')); ck('buttons',[l[1] for l in cp._default('LABELS')[4][1:]]==['Set as Default','Use the Default Here'],cp._default('LABELS'))
import tempfile; f=os.path.join(tempfile.gettempdir(),'usual_old.blend'); mods.add([r[0] for r in mods.listed() if 'dimmer' in r[0]][0],bpy.context.scene); tags.use(n.tags,'Neon'); bpy.ops.wm.save_as_mainfile(filepath=f)
new(); n=bpy.context.scene.flow_net; ck('nothing set yet',n.tags.style=='Cards'); tags.use(n.tags,'Hologram'); n.tags.size=15; n.show_ground=g; M.use_style(n.power_look,'Lightning' if 'Lightning' in M.styles.every('ELECTRIC') else list(M.styles.every('ELECTRIC'))[2]); p=n.power_look.style
ck('set',bpy.ops.flow_sim.default(kind='LABELS',action='SET')=={'FINISHED'}); bpy.ops.flow_sim.default(kind='ELECTRIC',action='SET')
ck('now default',D.is_default(n,'LABELS') and [l[1] for l in cp._default('LABELS')[4][1:]]==['Restore the Original Default'],cp._default('LABELS')); print(open(D._path()).read()[:200])
n=new(); ck('new file',n.tags.style=='Hologram' and abs(n.tags.size-15)<1e-4 and n.show_ground==g and n.power_look.style==p and n.look.style=='Particles',(n.tags.style,n.tags.size,n.power_look.style))
bpy.ops.wm.open_mainfile(filepath=f); n=bpy.context.scene.flow_net; ck('older file keeps its own',n.tags.style=='Neon' and n.power_look.style!=p); L.tick(); ck('also later',n.tags.style=='Neon')
s=bpy.data.scenes.new('B'); bpy.context.window.scene=s if bpy.context.window else s
D.dress(s); ck('new scene',s.flow_net.tags.style=='Hologram')
bpy.ops.flow_sim.default(kind='LABELS',action='USE'); n=bpy.context.scene.flow_net; ck('use here',n.tags.style=='Hologram')
# a file without parts whose look was changed by hand, from before there were defaults
new(); n=bpy.context.scene.flow_net; tags.use(n.tags,'Paper'); n.dressed=False; bpy.ops.wm.save_as_mainfile(filepath=f); bpy.ops.wm.open_mainfile(filepath=f); n=bpy.context.scene.flow_net; ck('by hand stays',n.tags.style=='Paper' and n.dressed)
bpy.ops.flow_sim.default(kind='LABELS',action='FORGET'); n=new(); ck('way back',n.tags.style=='Cards' and n.power_look.style==p); bpy.ops.flow_sim.default(kind='ELECTRIC',action='FORGET'); n=new(); ck('all original',all(D.is_default(n,k) for k in D.KINDS) and not D.chosen())
open(D._path(True),'w').write('{"LABELS": 3, "FLUID": {"settings": {"speed": "x"}, "scene": {"fluid_color": "NO"}}, "X": {}}'); D._cache['stamp']=None; n=new(); ck('a broken file',n.tags.style=='Cards' and n.look.speed==1,n.look.speed)
open(D._path(True),'w').write('nonsense'); D._cache['stamp']=None; new(); ck('nonsense',D.chosen()=={})
os.remove(D._path())
print('BAD',bad)
