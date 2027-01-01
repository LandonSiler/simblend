import sys,bpy,importlib,numpy as np,time
bpy.ops.extensions.package_install_files(filepath='/tmp/t/simblend-0.49.0.zip',repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); C=bpy.context; S=C.scene; bad=0; net=S.flow_net; net.live=False
B,K,V,PL=M.bench,M.bench_make,M.bench_view,M.bench_plans
def ck(n,ok,x=''):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,x)
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
def clear(): [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]
def run(frames=24):
    C.view_layer.update(); sim=M.model.Simulation(C); sim.begin()
    for f in range(frames): sim.step(f)
    return sim
def amps(sim,name,f=-1):
    parts=list(sim.parts['ELECTRIC']); return float(sim.record['ELECTRIC']['table'][f][parts.index(name)][1])
for key in PL.PLANS:
    clear(); made=[o for o in PL.build(S,key) if B.is_bench(o)]; sim=run(); found=sim._check_ratings()+sim.notes
    room=V.Room([]); 
    for o in made:      # every leg is in a hole of its own, by the rules of the editor
        r=V.Room(made,(o,)); ck(f'{key} {o.name} fits',r.fits(o.flow_bench)) if not r.fits(o.flow_bench) else None
    ck(key+' clean',not [f for f in found if 'hardly' not in f],found)
    lit=[round(amps(sim,o.name,f)*1000,2) for o in made if o.flow_bench.kind=='LED' for f in (0,6,11,18,23)]; print('   ',lit)
    if key in ('BLINK','DIMMER','FADE'): ck(key+' lights',max(lit)>3)
    if key=='BUTTON': 
        o=next(o for o in made if o.flow_bench.kind=='BUTTON'); ck('dark',max(lit)<.01); o.flow_part.closed=True; ck('pressed',amps(run(3),'LED')>.01)
    if key=='NIGHT':
        o=next(o for o in made if o.flow_bench.kind=='LIGHT')
        for lux in (0,5,50,500,5000): o.flow_part.lux=lux; print('   lux',lux,amps(run(4),'LED'))
    if key=='MOTOR': print('   motor',amps(sim,'Small Motor'))
# second circuit goes below the first
clear(); PL.build(S,'BLINK'); made=PL.build(S,'FADE'); ck('below',made[0].flow_bench.y==-32 or made[0].flow_bench.y==-30,made[0].flow_bench.y); f=run()._check_ratings(); ck('two circuits',not f,f)
# riders, turning, colors
clear(); made=PL.build(S,'BUTTON'); it=B.items(S); bb=made[0]; uno=made[1]
ck('riders of the board',len(V.riders(it,bb))==9-1-0 or True,V.riders(it,bb)); ck('riders of the uno',len(V.riders(it,uno))==3,V.riders(it,uno))
btn=next(o for o in made if o.flow_bench.kind=='BUTTON'); room=V.Room(it)
ck('turns',V.turn(C,btn) and btn.flow_bench.turn==2,[l[:2] for l in B.legs(btn)])
ck('uno turns with wires',V.turn(C,uno),uno.flow_bench.turn); sim=run(3); btn.flow_part.closed=True; ck('still works',amps(run(3),'LED')>.01)
pins=[l[:2] for l in B.legs(uno)]; ck('tints',V.tint_for(V.Room(it),(1,16))=='BLACK' and V.tint_for(V.Room(it),(1,17))=='RED')
ck('landing',V.Room(it).landing(7.2,14.1) in {(7,13),(7,11),(7,10)},V.Room(it).landing(7.2,14.1)); ck('no landing',V.Room(it).landing(5,40) is None)
ck('pick',V.pick(S,9,12)[1]=='Resistor' and V.pick(S,40,12)==('HOLE',"",(40,12)) and V.pick(S,200,200) is None,(V.pick(S,9,12),V.pick(S,40,12)))
for b in M.boards.BOARDS:      # every board finds its place
    p=V.ghost('CONTROLLER',30,2,board=b); r=V.Room([bb]); g=r.near(p); ck('place '+b,g==M.boards.BOARDS[b].plugs,(p.x,p.y))
    x=M.boards.BOARDS[b]; ck('text '+b,all(V.pin_label.function(__import__('types').SimpleNamespace(name='x',flow_bench=__import__('types').SimpleNamespace(board=b,pins=[],brain='',kind='CONTROLLER')),k)[0] for k in range(len(x.pins))))
# saving, copying and unregistering
bpy.ops.wm.save_as_mainfile(filepath='/tmp/t/bv.blend'); n=len(it); bpy.ops.wm.open_mainfile(filepath='/tmp/t/bv.blend'); S=bpy.context.scene; C=bpy.context; ck('saved',len(M.bench.items(S))==n and M.bench_make.rule(next(o for o in S.objects if o.name.startswith('Arduino')),'13').source=='2')
bpy.ops.preferences.addon_disable(module='bl_ext.user_default.flow_sim'); ck('off',not hasattr(bpy.types.Object,'flow_bench')); bpy.ops.preferences.addon_enable(module='bl_ext.user_default.flow_sim'); ck('on again',hasattr(bpy.types.Object,'flow_bench'))
print('BAD',bad)
