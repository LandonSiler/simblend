import sys,bpy,importlib,time
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); bad=0
if not bpy.app.binary_path: bpy.app.binary_path='/tmp/full/b/blender' if bpy.app.version<(5,0) else '/tmp/full/a/blender'
X=M.proof; t=time.time(); print(bpy.ops.flow_sim.proof())
while X.now['busy'] and time.time()-t<110: time.sleep(.3)
print('%.0f s'%(time.time()-t),X.now['fault'],X.now['path']); R=X.now['rows'] or []
for r in R:
    if r['area']=='Loads': print(r['what'][:95],r['got'],r['want'],r['off'])
    if not r['fine'] and not r['limit']: bad+=1; print('OFF',r['what'],r['got'],r['want'],r['off'])
if len(R)<260: bad+=1; print('too few rows',len(R))
print(len(R),'rows'); print('BAD',bad)
