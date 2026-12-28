# fetches the compiler as the extension does, into the cache of the tests
import bpy,sys,os,importlib,time,subprocess
bpy.ops.extensions.package_install_files(filepath=sys.argv[-1],repo='user_default',enable_on_install=True)
K=importlib.import_module('bl_ext.user_default.flow_sim.extensions.flow_controller'); H=os.environ['FLOW_TEST_CACHE']
if not K.sketch.find('',H+'/compiler'):
    K.compiler.fetch(H)
    while K.compiler.now['busy']: time.sleep(.5)
c=K.sketch.find('',os.path.join(H,'compiler')); print(K.compiler.now['text'],c); print('BAD',int(not c))
