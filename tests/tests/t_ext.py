import bpy,sys,os,json,shutil,zipfile,importlib
Z=sys.argv[-1]; bad=0
def ck(n,ok,*x):
    global bad
    if not ok: bad+=1; print('FAIL',n,*x)
R=os.environ['BLENDER_USER_RESOURCES']; shutil.rmtree(R+'/extensions',1)
print(bpy.ops.extensions.package_install_files(filepath=Z,repo='user_default',enable_on_install=True))
P='bl_ext.user_default.flow_sim'; M=importlib.import_module(P); X=importlib.import_module(P+'.extend'); V=importlib.import_module(P+'.extend_view'); A=bpy.types.WindowManager.flow_api
st=lambda:{r['id']:X.state(r) for r in X.rows()}
print(st(),X._faults); ck('first',st()=={'flow_controller':'ON','flow_aquaponics':'ON','flow_ai':'OFF'},st())
X.switch('flow_ai',True); s=A.settings('flow_ai'); ck('ai on',s is not None and s.model=='claude-opus-5-6'); s.key='abc'; s.outside=False
print([r[:2] for r in s.page()]); print([r[:2] for r in A.settings('flow_controller').page()])
ck('put',V.put('flow_ai','effort','high') and s.effort=='high'); ck('put bad',not V.put('flow_ai','effort','zz'))
X.switch('flow_ai',False); ck('gone',A.settings('flow_ai') is None and not hasattr(bpy.types,'FLOW_AI_OT_desktop') and not any('extensions.flow_ai' in n for n in sys.modules))
X.switch('flow_ai',True); ck('kept',A.settings('flow_ai').key=='abc')
# add-on off and on
bpy.ops.preferences.addon_disable(module=P); ck('no left',not hasattr(bpy.types.WindowManager,'flow_api') and 'flow_program' not in bpy.types.Object.bl_rna.properties)
bpy.ops.preferences.addon_enable(module=P); X=importlib.import_module(P+'.extend'); V=importlib.import_module(P+'.extend_view'); A=bpy.types.WindowManager.flow_api
ck('remembered',st()['flow_ai']=='ON',st())
# one of our own
T='/tmp/t/ext_'+os.path.basename(R); shutil.rmtree(T,1); os.makedirs(T)
def make(name,about,code,pre='',more=()):
    with zipfile.ZipFile(f'{T}/{name}.zip','w') as z:
        if about is not None: z.writestr(pre+'flow_extension.toml',about)
        z.writestr(pre+'__init__.py',code)
        for a,b in more: z.writestr(a,b)
    return f'{T}/{name}.zip'
ab='id="my_one"\nname="Mine"\nversion="%s"\napi=%s\nline="x"\n'
code='''import bpy
from . import other
class Settings(bpy.types.PropertyGroup):
    n: bpy.props.IntProperty(default=4,min=0,max=9)
    f: bpy.props.FloatProperty(default=1.5)
    p: bpy.props.StringProperty(subtype='DIR_PATH')
def register(): bpy.types.WindowManager.my_flag=other.V
def unregister(): del bpy.types.WindowManager.my_flag
'''
def raises(f,*a):
    try: f(*a)
    except X.ExtensionError as e: return str(e)
for n,z in (('no toml',make('a',None,'')),('blender',make('b',None,'',more=[('blender_manifest.toml','')])),('evil',make('c',ab%('1.0','1'),'',more=[('../x.py','')])),('newer',make('d',ab%('1.0','9'),'')),
  ('bad id',make('e','id="../x"\nversion="1"\napi=1','')),('no api',make('f','id="abc"\nversion="1"',''))):
    r=raises(X.install,z); print(n,'|',r); ck(n,r)
open(T+'/n.zip','w').write('zz'); ck('no zip',raises(X.install,T+'/n.zip')); ck('clean',os.listdir(X.home())==[],os.listdir(X.home()))
z=make('g',ab%('1.0.0','1'),code,'my_one/',[('my_one/other.py','V=1')]); ck('inst',X.install(z)=='my_one'); ck('asks',st()['my_one']=='ASK' and raises(X.switch,'my_one',True)); ck('not run',not hasattr(bpy.types.WindowManager,'my_flag'))
X.allow('my_one'); X.switch('my_one',True); ck('runs',bpy.types.WindowManager.my_flag==1)
ck('num',V.put('my_one','n','12') and A.settings('my_one').n==9); ck('num2',not V.put('my_one','n','abc')); ck('num3',V.put('my_one','f','2,5') and A.settings('my_one').f==2.5)
fo=A.folder('my_one','x'); open(fo+'/k','w').write('1')
open(X.home()+'/my_one/other.py','w').write('V=2'); X.reload('my_one'); ck('changed asks',st()['my_one']=='ASK' and not hasattr(bpy.types.WindowManager,'my_flag'),st())
X.allow('my_one'); X.switch('my_one',True); ck('runs 2',bpy.types.WindowManager.my_flag==2)
z=make('h',ab%('1.1.0','1'),code.replace("def register(): ","def register():\n    raise ValueError('boom')\n    "),'',[('other.py','V=3')]); X.install(z); ck('update asks',st()['my_one']=='ASK'); X.allow('my_one'); r=raises(X.switch,'my_one',True); ck('fault','boom' in r and st()['my_one']=='FAULT' and st()['flow_ai']=='ON',r); print(X.fault('my_one')[1][-200:])
X.remove('my_one'); ck('removed','my_one' not in st() and os.path.exists(fo+'/k'))
# newer copy of a shipped one
VQ=X.find('flow_aquaponics')['version']; sh=X.SHIPPED+'/flow_aquaponics'; z=T+'/aq.zip'
def aq(v):
    with zipfile.ZipFile(z,'w') as q:
        for f in os.listdir(sh):
            if os.path.isfile(sh+'/'+f): q.writestr(f,open(sh+'/'+f).read().replace('version = "'+VQ+'"',f'version = "{v}"'))
aq(VQ); ck('same',raises(X.install,z)); aq('0.9.0'); X.install(z); ck('newer asks',st()['flow_aquaponics']=='ASK'); X.allow('flow_aquaponics'); X.switch('flow_aquaponics',True); ck('newer on',X.find('flow_aquaponics')['own'])
X.remove('flow_aquaponics'); print(st()); ck('ours back',st()['flow_aquaponics']=='ON' and 'aquaponics' in bpy.types.WindowManager.flow_packs)
# separate add-ons from before
X.switch('flow_ai',False); X.switch('flow_controller',False)
OLD='/mnt/project-files/flow_sim/'
for n in ('flow_controller-0.1.0','flow_ai-0.2.0'): print(bpy.ops.extensions.package_install_files(filepath=OLD+n+'.zip',repo='user_default',enable_on_install=True))
ck('sep',st()['flow_ai']=='SEPARATE'==st()['flow_controller'] and raises(X.switch,'flow_ai',True),st())
p=bpy.context.preferences.addons['bl_ext.user_default.flow_ai'].preferences; p.key='sk-old'; p.effort='low'; p.bubble=False
K=importlib.import_module('bl_ext.user_default.flow_controller'); K.allow('MICROPYTHON','x=1')
X.move_over('flow_ai'); X.move_over('flow_controller'); ck('moved',st()['flow_ai']=='ON'==st()['flow_controller'],st())
s=A.settings('flow_ai'); ck('settings',(s.key,s.effort,s.bubble)==('sk-old','low',False)); K=importlib.import_module(P+'.extensions.flow_controller'); ck('trust',len(K._trusted)==1 and K.__file__.count('flow_sim'))
ck('old off',not any(k.endswith(('.flow_ai','.flow_controller')) for k in bpy.context.preferences.addons.keys()))
print(A.extensions()); print('BAD',bad)
k=X.install('/tmp/t/rain.zip'); X.allow(k); X.switch(k,True); print('doc',X.state(X.find(k)),A.settings(k).page()[0]); print('BAD',bad+(X.state(X.find(k))!='ON'))
