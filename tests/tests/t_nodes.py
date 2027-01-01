import sys,bpy,importlib,json
bpy.ops.extensions.package_install_files(filepath='/tmp/t/simblend-0.47.0.zip',repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); N=M.nodes; X=M.examples; C=bpy.context; S=C.scene; net=S.flow_net; bad=0
def ck(n,ok,x=''):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,x)
def wires(): return sorted((a.node.part.name if a.node.part else '?',a.identifier,b.node.part.name if b.node.part else '?',b.identifier) for _l,a,b in N._wires(net.tree))
def fresh():
    M.clear(C); [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]
    if net.tree: bpy.data.node_groups.remove(net.tree)
    net.connect='BOTH'; net.frames=20; net.warnings=''; S.cursor.location=(0,0,0)
J=lambda: sorted(tuple(sorted((a.obj.name,b.obj.name))) for js in M.model.Simulation(C).joints.values() for a,i,b,j in js)
for k in X.BUILD:
    fresh(); print(bpy.ops.flow_sim.example(kind=k),net.warnings); w=wires(); [print('    ',x) for x in w]
    ck(k+' nodes',len(net.tree.nodes)==len(M.model.parts_in(S))); ck(k+' wires = joints',{tuple(sorted((a,b))) for a,_,b,_ in w}==set(J()),(len(w),len(set(J()))))
    for n in net.tree.nodes: print('       ',n.bl_idname,n.name,tuple(round(v) for v in n.location))
# cut a touching wire
t=net.tree; before=wires(); l=next(l for l in t.links if l.to_node.part.name=='Mixing Tank' or l.from_node.part.name=='Mixing Tank'); t.links.remove(l); N.push(t) ; N.refresh(S,True)
ck('cut stays cut',len(wires())==len(before)-1); ck('cut in sim',len(set(J()))==len(before)-1)
a=N.part_nodes(t); o=bpy.data.objects; t.links.new(a[o['Mixing Tank']].inputs[0],a[o['Mixing Pipe']].outputs[0]); N.refresh(S,True); ck('drawn again',len(wires())==len(before)); ck('cuts gone',not any(len(x.flow_part.cuts) for x in o if x.type=='MESH')); ck('sim again',len(set(J()))==len(before))
# aquaponic-like loop layout and valve moved by hand
fresh(); bpy.ops.flow_sim.example(kind='WATER'); t=net.tree; a=N.part_nodes(t); o=bpy.data.objects; v=a[o['Valve']]
l=next(l for l in t.links if l.to_node==v); t.links.remove(l); l=next(l for l in t.links if l.from_node==v); t.links.remove(l); t.links.new(v.inputs[0],a[o['Outlet Pipe']].outputs[0]); t.links.new(a[o['Down Pipe']].inputs[0],v.outputs[0]); N.push(t); N.refresh(S,True)
ck('valve turned by hand stays',[w for w in wires() if 'Valve' in w]==[('Outlet Pipe','OUT','Valve','IN'),('Valve','OUT','Down Pipe','IN')],[w for w in wires() if 'Valve' in w]); s=M.run(C); ck('valve still two sides',{x['side'] for x in s.parts['FLUID']['Valve'].spots}=={0,1})
# wrong kind is refused
fresh(); g=X.box(C,'G','GENERATOR',(0,0,0),(1,1,1)); q=X.box(C,'T','TANK',(5,0,0),(1,1,1)); h=X.box(C,'P','PUMP',(10,0,0),(1,1,1)); q2=X.box(C,'T2','TANK',(15,0,0),(1,1,1),fill=10)
C.view_layer.update(); t=N.ensure(S); a=N.part_nodes(t); t.links.new(a[q].inputs[0],a[g].outputs[0]); N.refresh(S); ck('electric to fluid refused',wires()==[],wires())
t.links.new(a[h].inputs['In'],a[q].outputs[0]); t.links.new(a[q2].inputs[0],a[h].outputs[0]); t.links.new(a[h].inputs['Power'],a[g].outputs[0]); N.refresh(S,True); print(wires()); ck('three wires',len(wires())==3); ck('pump powered by wire',h.flow_part.powered)
s=M.run(C); P=s.parts['FLUID']['P']; ck('pump sides from wires',[x['side'] for x in P.spots]==[0,1]); tb=s.record['FLUID']['table']; ck('pumped',tb[-1,list(s.parts['FLUID']).index('T2'),5]>tb[0,list(s.parts['FLUID']).index('T2'),5])
for l in list(t.links):
    if l.to_node==a[h] and l.to_socket.identifier=='IN' or l.from_node==a[h]: t.links.remove(l)
t.links.new(a[h].inputs['In'],a[q2].outputs[0]); t.links.new(a[q].inputs[0],a[h].outputs[0]); N.refresh(S,True); s=M.run(C); tb=s.record['FLUID']['table']; ck('reversed wires reverse the pump',tb[-1,list(s.parts['FLUID']).index('T2'),5]<tb[0,list(s.parts['FLUID']).index('T2'),5]); 
# role change, node delete, object delete, copy
q.flow_part.role='SUPPLY'; N.refresh(S,True); ck('role change swaps node',N.part_nodes(t)[q].bl_idname=='FlowNodeSupply'); ck('wires survive',len(wires())==3,wires())
t.nodes.remove(N.part_nodes(t)[q]); N.refresh(S); ck('node delete frees mesh',q.flow_part.role=='NONE' and q.name in o); q.flow_part.role='TANK'; N.refresh(S,True); ck('comes back wired',len(wires())==3,wires())
bpy.data.objects.remove(q2); N.refresh(S,True); ck('mesh delete removes node',len(t.nodes)==3)
# new node without mesh, wired first
n1=t.nodes.new('FlowNodeTank'); n2=t.nodes.new('FlowNodePipe'); t.links.new(n2.inputs[0],N.part_nodes(t)[q].outputs[0]); t.links.new(n1.inputs[0],n2.outputs[0]); N.refresh(S,True); ck('empty nodes stay',len(t.nodes)==5)
print(bpy.ops.flow_sim.node_mesh(node=n1.name,source='NEW')); print(bpy.ops.flow_sim.node_mesh(node=n2.name,source='NEW')); C.view_layer.update(); N.refresh(S,True); print(wires()); ck('new pipe joins the two only',len([1 for x in wires() if 'Pipe' in (x[0],x[2])])==2)
s=M.run(C); print(net.warnings)
# save, load
bpy.ops.wm.save_as_mainfile(filepath='/tmp/t/nt.blend'); w=wires(); bpy.ops.wm.open_mainfile(filepath='/tmp/t/nt.blend'); C=bpy.context; S=C.scene; net=S.flow_net; ck('reopen',wires()==w); N.refresh(S,True); ck('stable',wires()==w)
print('BAD',bad)
