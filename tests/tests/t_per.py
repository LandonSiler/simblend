import bpy,sys,os,importlib,shutil
R=os.environ['BLENDER_USER_RESOURCES']; first=not os.path.exists(R+'/mark')
P='bl_ext.user_default.flow_sim'
if first:
    shutil.rmtree(R,1); os.makedirs(R); 
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.extensions.package_install_files(filepath=sys.argv[-1],repo='user_default',enable_on_install=True)
    X=importlib.import_module(P+'.extend'); A=bpy.types.WindowManager.flow_api; X.switch('flow_ai',True); X.switch('flow_aquaponics',False); A.settings('flow_ai').key='kk'; A.settings('flow_controller').autorun=False
    bpy.ops.wm.save_userpref(); open(R+'/mark','w').write('x')
else:
    bpy.ops.wm.read_userpref(); X=importlib.import_module(P+'.extend'); A=bpy.types.WindowManager.flow_api; s=A.settings('flow_ai')
    print(sorted((r['id'],X.state(r)) for r in X.rows())); ok=X.is_on('flow_ai') and not X.is_on('flow_aquaponics') and s.key=='kk' and not A.settings('flow_controller').autorun; print('BAD',int(not ok))
    # an update keeps them
    bpy.ops.extensions.package_install_files(filepath=sys.argv[-1],repo='user_default',enable_on_install=True); X=importlib.import_module(P+'.extend'); A=bpy.types.WindowManager.flow_api; print('update','BAD',int(not(X.is_on('flow_ai') and A.settings('flow_ai').key=='kk')))
