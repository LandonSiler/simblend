"""Links are out while Blender goes a step back, and all of them are there again afterwards."""
exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import importlib
def ck(n,ok,*x):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,*x)
P='bl_ext.user_default.flow_sim.'; U=importlib.import_module(P+'undo'); L=importlib.import_module(P+'modules'); N=importlib.import_module(P+'nodes'); H=bpy.app.handlers
names=dict((m['name'],k) for k,m in L.listed()); S=bpy.context.scene
for w in ('LED Dimmer',*[n for n in names if 'Solar' in n][:1]): L.add(names[w],S)
def snap(): return {(p,o.name): sorted((str(path),n,t.name) for path,n,t in U._links(o)) for p,o in U._owners()}|{('node',t.name,n.name):[(k,x.name) for _,k,x in U._links(n)] for p,t in U._owners() if p=='node_groups' for n in t.nodes if n.bl_idname.startswith('Flow')}
a=snap(); n=sum(map(len,a.values())); ck('links there',n>20,n)
ck('hooks',H.undo_pre[-1]==U.untie and H.undo_post[0]==U.tie and H.redo_pre[-1]==U.untie and H.redo_post[0]==U.tie)
b0=N._state['busy']; U.untie(); ck('none left',not any(snap().values())); ck('nodes wait',N._state['busy'])
U.tie(); b=snap(); ck('same again',b==a,[k for k in a if a[k]!=b.get(k)][:4]); ck('no marks',not any(U.MARK in o for _p,o in U._owners())); ck('nodes go on',N._state['busy']==b0)
U.untie(); gone=next(o for o in S.objects if o.type=='MESH' and o.flow_part.role=='LED'); g=gone.name; bpy.data.objects.remove(gone); U.tie(); c=snap()
ck('no link to what is gone',not any(t[-1]==g for r in c.values() for t in r) and sum(map(len,c.values()))>n/2,sum(map(len,c.values())))
U.untie(); U.untie(); U.tie(); U.tie(); ck('twice is harmless',snap()==c)
print('BAD',bad)
