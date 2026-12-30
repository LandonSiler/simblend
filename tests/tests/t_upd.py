import bpy,sys,os,json,shutil,zipfile,importlib,time
Z=sys.argv[-1]; bad=0
def ck(n,ok,*x):
    global bad
    if not ok: bad+=1; print('FAIL',n,*x)
    else: print('ok',n)
R=os.environ['BLENDER_USER_RESOURCES']; shutil.rmtree(R+'/extensions',1)
bpy.ops.extensions.package_install_files(filepath=Z,repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; imp=lambda n: importlib.import_module(P+'.'+n) if n else sys.modules[P]
U=imp('updater'); V0=U.OWN['version']; W=os.path.join(R,'zips'); shutil.rmtree(W,1); os.makedirs(W)
def make(name,ver,edit={},man=lambda t:t,news=None,drop=()):
    p=os.path.join(W,name)
    with zipfile.ZipFile(Z) as a, zipfile.ZipFile(p,'w',zipfile.ZIP_DEFLATED) as b:
        for i in a.infolist():
            d=a.read(i)
            if i.filename in drop: continue
            if i.filename=='blender_manifest.toml': d=man(d.decode().replace(f'version = "{V0}"',f'version = "{ver}"')).encode()
            if i.filename in edit: d=edit[i.filename](d.decode()).encode()
            if i.filename=='NEWS.md' and news: d=news.encode()
            b.writestr(i.filename,d)
    os.utime(p,(time.time()-100,)*2); return p
def look(): U._seen.clear(); return U.newest([W,W+'/none'],tuple(bpy.app.version))
ck('nothing',look()==(None,None))
make('simblend_0.1.0.zip','0.1.0'); make('other.zip','9.0.0'); make('simblend_0.0.9 (2).zip',V0); ck('older, same and other names',look()==(None,None),look())
open(W+'/simblend_9.0.0.zip','wb').write(b'PK junk'); os.utime(W+'/simblend_9.0.0.zip',(1,1)); r=look(); ck('junk',r[0] is None and "can't be read" in r[1],r)
def why(*a,**k):
    try: U.check(make('simblend_9.0.0.zip','9.0.0',*a,**k)); return ''
    except U.UpdateError as e: return str(e)
ck('other id',why(man=lambda t:t.replace('id = "flow_sim"','id = "evil"'))=='It is not SimBlend'); ck('too new blender','needs Blender 9.1.0' in why(man=lambda t:t.replace('blender_version_min = "4.5.0"','blender_version_min = "9.1.0"')))
ck('no code',why(drop=('nodes.py',))=='It is not SimBlend'); ck('bad toml',"can't be read" in why(man=lambda t:t+'\n[[['))
f=open(make('simblend_9.0.0.zip','9.0.0'),'rb'); d=f.read(); f.close()
b=bytearray(d); b[len(d)//3]^=255; open(W+'/simblend_9.0.0.zip','wb').write(bytes(b)); os.utime(W+'/simblend_9.0.0.zip',(1,1)); r=look(); ck('damaged',r[0] is None and r[1],r)
open(W+'/simblend_9.0.0.zip','wb').write(d[:len(d)//2]); os.utime(W+'/simblend_9.0.0.zip',(1,1)); ck('half',look()[0] is None)
with zipfile.ZipFile(W+'/simblend_9.0.0.zip','w') as z: z.writestr('../x.py','')
os.utime(W+'/simblend_9.0.0.zip',(1,1)); ck('outside','outside' in look()[1]); os.remove(W+'/simblend_9.0.0.zip')
new=make('SimBlend_0.99.1 (1).zip','0.99.1',news='# n\n## 0.99.1\n- A\n- B\n## 0.0.1\n- C'); make('simblend_0.31.0.zip','0.31.0'); r=look()[0]; ck('newest',r and r['version']=='0.99.1' and r['news']==['A','B'] and not r['restart'],r)
ck('wheels',U.check(make('w.zip','0.40.0',man=lambda t:t.replace('pyflakes-4.1.0','pyflakes-4.2.0')))['restart'])
# settings to keep
X=imp('extend'); own=bpy.context.preferences.addons[P].preferences; own.scenery='DUSK'; own.auto_mesh=False; X.switch('flow_ai',True); s=X.settings('flow_ai'); s.key='sk-1'; s.effort='low'
own.updates.folder=W; own.updates.downloads=False; ck('folders',U.folders()==[W],U.folders())
bpy.ops.flow_sim.example(kind='SOLAR POWER'); n=len(bpy.context.scene.flow_net.tree.nodes)
def state(ver):
    M=sys.modules[P]; own=bpy.context.preferences.addons[P].preferences; s=imp('extend').settings('flow_ai')
    return M.updater.OWN['version']==ver and own.scenery=='DUSK' and not own.auto_mesh and s is not None and s.key=='sk-1' and s.effort=='low' and own.updates.folder==W and len(bpy.context.scene.flow_net.tree.nodes)==n and bpy.types.WindowManager.flow_api is not None
bpy.ops.wm.save_userpref()
U=imp('updater'); row,fault=U.swap(W+'/w.zip'.replace('w.','b.') if 0 else make('g.zip','0.32.0',man=lambda t:t.replace('blender_version_min = "4.5.0"','blender_version_min = "9.1.0"'))); ck('refused before anything',"needs Blender" in fault and state(V0) and imp('updater') is U,fault)
# a good one
row,fault=U.swap(new); ck('updated',fault=='' and state('0.99.1'),fault); U=imp('updater'); ck('kept old',U.previous() and U.previous()[1]==V0,U.previous()); ck('one copy',sum('flow_sim' in k for k in bpy.context.preferences.addons.keys())==1)
row,fault=U.swap(U.previous()[0],skip='0.99.1'); ck('went back',fault=='' and state(V0),fault); U=imp('updater'); ck('kept new',U.previous()[1]=='0.99.1'); own=bpy.context.preferences.addons[P].preferences; ck('skips',own.updates.skip=='0.99.1')
U._now['found']=look()[0]; ck('no notice',U.offered() is None and U.found()); own.updates.skip=''; ck('notice',U.offered()['version']=='0.99.1')
print([r[:2] for r in own.updates.page()]); ck('page',any(r[0]=='BUTTON' and 'Update' in r[1] for r in own.updates.page()))
repo=U._repo(); repo.use_remote_url=True; ck('managed','Blender itself' in U.managed()); repo.use_remote_url=False
# broken ones last, because what is left of them stays in this Blender
B=[make('b0.zip','0.31.0',{'__init__.py':lambda t:t.replace('def register():\n','def register():\n    raise RuntimeError("boom")\n')}),make('b1.zip','0.31.1',{'live.py':lambda t:t.replace('def start():\n','def start():\n    raise RuntimeError("boom")\n')}),make('b2.zip','0.31.2',{'nodes.py':lambda t:t+'\n(('})]
X=os.environ.get('BLENDER_APP') or bpy.app.binary_path
if X:
    t=time.time(); ck('good one passes the trial',U.try_out(new,X)==''); print('trial',time.time()-t)
    for p in B: r=U.try_out(p,X); print(r); ck('trial finds it','did not start' in r,r)
k=int(os.environ.get('WHICH','2')); bpy.context.preferences.use_preferences_save=True
D=os.path.dirname(sys.modules[P].__file__); row,fault=U.swap(B[k]); print(fault)
import tomllib; ck('old files back',tomllib.load(open(D+'/blender_manifest.toml','rb'))['version']==V0); ck('told','is back' in fault,fault)
if 'starts when' in fault: ck('settings safe',not bpy.context.preferences.use_preferences_save)
else: ck('all back',state(V0))
print('BAD',bad)
