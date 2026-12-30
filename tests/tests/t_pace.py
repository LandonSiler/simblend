# How long every page takes to draw, in a picture of its own, and how long the live mode and the handlers take. Needs Blender 5.3 for the drawing.
import sys,bpy,importlib,time,json,os,cProfile,pstats
import numpy as np
from mathutils import Matrix
bpy.ops.extensions.package_install_files(filepath='/tmp/t/simblend-0.34.0.zip',repo='user_default',enable_on_install=True)
D='bl_ext.user_default.flow_sim'; M=importlib.import_module(D); C=bpy.context; bad=0; out={}
m=lambda n: importlib.import_module(D+'.'+n)
def ck(n,ok,x=''):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,x)
import gpu
can=hasattr(gpu,'init')
if can:
    gpu.init(); print('card',gpu.platform.renderer_get(),gpu.platform.backend_type_get())
g,mv,cv,bv,ev,sv,live,mods,guide_nodes=[m(n) for n in ('guide','modules_view','chem_view','bench_view','extend_view','scope_view','live','modules','nodes')]
W=C.window_manager.windows[0]; area=next(a for a in W.screen.areas if a.type=='VIEW_3D')
READY=[k for k,_ in mv.listed()]
def load(n):
    for o in list(bpy.data.objects): bpy.data.objects.remove(o)
    live.drop()
    for i in range(n): mods.add(READY[(3,6,8,10,1,5,9,2)[i%8]],C.scene,(9*i,0,0))
    C.view_layer.update()
    for _ in range(40): live._tick()
class Under:
    def __enter__(s):
        s.r=next(r for r in area.regions if r.type=='WINDOW'); s.o=C.temp_override(window=W,area=area,region=s.r,space_data=area.spaces.active); s.o.__enter__(); s.p=gpu.types.GPUOffScreen(s.r.width,s.r.height); s.b=s.p.bind(); s.b.__enter__(); w,h=s.r.width,s.r.height; gpu.matrix.push(); gpu.matrix.push_projection(); gpu.matrix.load_matrix(Matrix()); gpu.matrix.load_projection_matrix(Matrix(((2/w,0,0,-1),(0,2/h,0,-1),(0,0,-1,0),(0,0,0,1)))); return s
    def __exit__(s,*a):
        gpu.matrix.pop_projection(); gpu.matrix.pop(); s.b.__exit__(*a); s.o.__exit__(*a); s.p.free()
    def end(s):         # a point that is drawn last and read back: by then the card has finished all before it
        if not hasattr(Under,'dot'): Under.dot=gpu.types.GPUOffScreen(1,1)
        with Under.dot.bind(): gpu.state.active_framebuffer_get().clear(color=(1,1,1,1))
        Under.dot.texture_color.read()
def drawn(name,fn,between=None,n=24):
    with Under() as u:
        for k in range(6):
            if between: between(k)
            fn(); u.end()
        a,b=[],[]
        p=cProfile.Profile()
        for k in range(n):
            if between: between(k)
            t=time.perf_counter(); fn(); s=time.perf_counter(); u.end(); a.append(s-t); b.append(time.perf_counter()-s)
        p.enable()
        for k in range(8):
            if between: between(k)
            fn()
        p.disable()
    st=pstats.Stats(p).stats; pick=lambda w: sum(v[2] for k,v in st.items() if w in k[2])*1000/8
    num=lambda w: sum(v[0] for k,v in st.items() if w in k[2])//8
    out[name]=dict(ms=round(1000*float(np.median(a)),2),worst=round(1000*max(a),2),card=round(1000*float(np.median(b)),2),text=round(pick('blf.draw'),2),texts=num('blf.draw'),batch=round(pick("'draw' of 'GPUBatch'"),2),batches=num("'draw' of 'GPUBatch'"))
    print(f'{name:34}',out[name],flush=True)
def timed(name,fn,n=40):
    a=[]
    for k in range(n): t=time.perf_counter(); fn(); a.append(time.perf_counter()-t)
    out[name]=dict(ms=round(1000*float(np.median(a)),2),worst=round(1000*max(a),2)); print(f'{name:34}',out[name],flush=True)
class Like:          # a hidden Blender has no size for its interface, so the pages are told that it is 1
    def __init__(s,real,**own): s.__dict__.update(own); s.__dict__['_real']=real
    def __getattr__(s,k): return getattr(s._real() if callable(s._real) and not isinstance(s._real,type(bpy)) else s._real,k)
prefs=Like(lambda: bpy.context.preferences,system=Like(lambda: bpy.context.preferences.system,ui_scale=1.0))
here=Like(lambda: bpy.context,preferences=prefs); fake=Like(bpy,context=here)
for k,v in list(sys.modules.items()):
    if k.startswith(D) and getattr(v,'bpy',None) is bpy: v.bpy=fake
def tab(t): area.type='NODE_EDITOR'; area.ui_type=t
if can:
    load(3)
    tab('FlowGuideTree'); drawn('Parts Guide',g.draw,lambda k:g.step(.03)); g.now['page']='LED'; drawn('Parts Guide page',g.draw,lambda k:g.step(.03)); g.now['page']=''
    tab('FlowModuleTree'); drawn('Modules',mv.draw,lambda k:mv.step(.03)); mv.now['page']=READY[3]; drawn('Modules page',mv.draw,lambda k:mv.step(.03)); mv.now['page']=''
    tab('FlowChemistryTree'); drawn('Chemistry',cv.draw,lambda k:cv.step(.03))
    tab('FlowExtensionTree'); drawn('Extensions',ev.draw,lambda k:ev.step(.03))
    tab('FlowScopeTree'); drawn('Oscilloscope',sv.draw)
    tab('FlowBenchTree'); drawn('Breadboard, 3 circuits',bv.draw)
    area.type='VIEW_3D'; drawn('Labels in 3D, 3 circuits',M.draw_labels)
for n in (3,8):
    load(n); print(len(live.model.parts_in(C.scene)),'parts')
    timed(f'Live at rest, {n} circuits',live.tick)
    if can and n==8:
        tab('FlowBenchTree'); drawn('Breadboard, 8 circuits',bv.draw); area.type='VIEW_3D'; drawn('Labels in 3D, 8 circuits',M.draw_labels)
json.dump(out,open(os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])) if False else os.environ.get('TMPDIR','/tmp'),'pace.json'),'w'),indent=1)
LIMIT={'Live at rest, 3 circuits':80,'Live at rest, 8 circuits':80}      # ms, several times of what is usual, as computers differ
for name,row in out.items():
    if row['ms']>LIMIT.get(name,250): bad+=1; print('  FAIL too slow',name,row['ms'])
print('BAD',bad)
