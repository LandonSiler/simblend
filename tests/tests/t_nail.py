"""Nails, screws and bolts: rules, joints of the structure, the Joints page, the 3D view, files, and the version history."""
import sys,bpy,importlib,math,os,tempfile,time,numpy as np
from mathutils import Vector
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; g=lambda n: importlib.import_module(P+'.'+n); L=g('loads'); V=g('loads_view'); F=g('fasten'); J=g('joints'); JP=g('joints_page'); fo=g('forms'); cv=g('canvas'); A=g('api'); U=g('updater'); X=g('extend_view'); bad=0
C=bpy.context; S=C.scene; s=S.flow_loads; f,i=.3048,.0254; LB=4.4482216
def ok(n,c,*a):
    global bad
    print('  ok ' if c else ' BAD ',n,*a); bad+=not c
def near(n,got,want,off=.02): ok(n,abs(got-want)<=off*abs(want)+1e-9,got,want)
def clear():
    for o in list(S.objects): bpy.data.objects.remove(o)
def bar(n,k,l,x,y,z,up): o=L.bar(C,k,Vector((x,y,z)),l*f,n,stands=up); C.view_layer.update(); return o
def frame(kg=350):
    clear(); bar('Post A','LUMBER:4x4',5,-4*f,0,2.5*f,True); bar('Post B','LUMBER:4x4',5,4*f,0,2.5*f,True); bar('Joist','LUMBER:2x10',9,0,-2.5*i,4*f,False)
    q=L.flat(C,(1.2,.04,.3),None,Vector((0,-2.5*i,4*f+9.25/2*i+.15)),'Crate','WEIGHT'); q.flow_load.mass=kg; C.view_layer.update()
def solve(): s.show=True; L.now['touched']=True; return J.now_solved(S)
def joint(*p): return J.contact(solve(),p)
def op(**k):
    try: return bpy.ops.flow_sim.joint(**k)
    except RuntimeError as e: return {str(e)}
# rules, against the examples of the American Wood Council and others
for k,w in ((F.modes(.148,2.25-.148,.75,4650,4650,90000),(658,235,219,230,105,118)),(F.modes(.5,3.5,3.5,4800,4800,45000),(2100,2100,966,957,957,663))):
    for (m,v),x in zip(k.items(),w): near('mode '+m,v,x,.006)
near('toe nail',min(F.modes(.148,1.598,1,16600*.42**1.84,16600*.42**1.84,90000).values()),96,.01); near('group',F.together(3,1,4,33.75,16.875,1.4e6,1.4e6),.97,.005)
near('pull out',F.pull_out(F.SIZES['NAIL:16d'],'FIR',1),39.5,.02)
# without fasteners nothing changes
frame(); b=solve(); use=b.use; c=b.contacts(); ok('two joints',[x.names for x in c]==[('Joist','Post A'),('Joist','Post B')] and not any(x.way for x in c),[x.names for x in c]); ok('fused',JP.share(c[0])=='Fused' and not b.fixed)
# the fewest
ok('nail all',op(what='ALL',kind='NAIL')=={'FINISHED'}); b=solve(); ok('all hold',len(b.fixed)==2 and all(x.use<=1 and not x.fault for x in b.fixed) and not b.loose,[(x.way.size.key,x.way.count,x.use) for x in b.fixed]); near('what goes in comes out',b.stood,-b.carried,1e-3)
load=sum(x.total[0] for x in b.fixed)/LB; near('they carry crate and joist',load,(350*9.80665+[p for p in b.solid if p.name=='Joist'][0].weight*9.80665)/LB,.02)
for k in ('SCREW','LAG','BOLT'):
    r=op(what='FIND',kind=k,a='Joist',b='Post A'); x=joint('Joist','Post A'); ok('fewest '+k,r=={'FINISHED'} and x.way.size.kind==k and x.use<=1,r,x.way.size.key,x.way.count,x.use)
one=J.find(S,('Post A','Joist')); ok('settings follow',one.size.startswith('BOLT'))
# fewer use more, too close splits, drilled holes help
one.size='NAIL:16d'; one.count=8; u8=joint('Joist','Post A').use; one.count=3; u3=joint('Joist','Post A').use; ok('fewer use more',u3>u8,u3,u8)
one.count=6; r0=joint('Joist','Post A').risk; one.edge_in=.15; x=joint('Joist','Post A'); ok('too close to the edge',x.risk>max(r0,1.3) and x.split()[0] in {'Possible','Likely'},r0,x.risk,x.split()); one.edge_in=0; one.size='NAIL:20d'; one.count=30; x=joint('Joist','Post A'); one.drilled=True; y=joint('Joist','Post A'); ok('drilled helps',y.risk<x.risk,x.risk,y.risk,JP.help_for(x)); one.drilled=False
one.size='NAIL:6d'; one.way='FACE'; x=joint('Joist','Post A'); ok('too short says so','Too short' in x.fault and 'would do' in x.fault,x.fault); one.way='AUTO'
one.size='BOLT:0.75'; one.count=4; b=solve(); p=next(p for p in b.solid if p.name=='Joist'); ok('holes make it weaker',len(p.weak)>0 and all(l<1 for _x,_u,l in p.weak),p.weak[:2])
# the pictures and settings, in every size, with the busiest and with a fault
Reg=type('R',(),{'x':0,'y':0,'width':1700,'height':900})()
def paint(j):
    for metric in (False,True):
        for w,h in ((1500,900),(1500,330),(700,500),(420,700),(320,200)):
            b,fr,pen=(cv.Canvas(1.0) for _ in range(3)); V.now.update(joint=j.names,cards=0.0,scroll=0.0); V._joint(b,fr,pen,(0,0,w,h),solve(),j,1.0,Reg,metric); v=np.array(pen.tris+fr.tris,float).reshape(-1,2); assert np.isfinite(v).all() and all(len(t)==4 and min(t)>=0 for t in pen.tones)
    return True
for key in ('NAIL:16d','NAIL:6d','SCREW:10x3','LAG:0.5x4','BOLT:0.5'):
    one.size=key; ok('page '+key,paint(joint('Joist','Post A'))); v,t,e,q=J.shapes(solve(),S); ok('3D '+key,len(v)==len(t) and len(e)==len(q) and len(v)>0 and np.isfinite(v).all() and np.isfinite(t).all())
one.edge_in=.2; one.size='LAG:0.5x4'; ok('page while it splits',paint(joint('Joist','Post A'))); one.edge_in=0
# clicks of the page
V.go('FAST'); V.click(C,'JOINT',('Joist','Post B')); ok('click selects both',{o.name for o in C.selected_objects}=={'Joist','Post B'} and V.now['joint']==('Joist','Post B'))
V.click(C,'JOINT_KIND','SCREW'); ok('kind',J.find(S,('Joist','Post B')).size.startswith('SCREW:')); V.click(C,'JOINT_SIZE','SCREW:12x3'); ok('size',J.find(S,('Joist','Post B')).size=='SCREW:12x3'); V.click(C,'JOINT_DO',('FIND','NAIL')); ok('find',J.find(S,('Joist','Post B')).size.startswith('NAIL:'))
for o in S.objects: o.select_set(o.name in ('Joist','Post A'))
ok('two selected pieces choose the joint',JP.chosen(solve(),V.now).names==('Joist','Post A')); V.click(C,'JOINT_DO',('REMOVE','NAIL')); ok('remove',J.find(S,('Joist','Post A')) is None and J.find(S,('Joist','Post B')) is not None and not joint('Joist','Post A').way); ok('page of a plain one',paint(joint('Joist','Post A')))
# names change, pieces go, copies, files
S.objects['Post B'].name='Pillar'; ok('renamed',len(solve().fixed)==1 and solve().fixed[0].names==('Joist','Pillar')); path=os.path.join(tempfile.mkdtemp(),'n.blend'); bpy.ops.wm.save_as_mainfile(filepath=path); n=J.find(S,('Joist','Pillar')).count; bpy.ops.wm.open_mainfile(filepath=path); C=bpy.context; S=C.scene; s=S.flow_loads
ok('kept in the file',J.find(S,('Joist','Pillar')).count==n and len(solve().fixed)==1); bpy.data.objects.remove(S.objects['Pillar']); solve(); ok('a piece that is gone',J.valid(S)==[] and not solve().fixed)
# nails at an angle, boards on each other, steel, and what can't be joined
clear(); bar('Stud','LUMBER:2x4',4,0,0,2*f+1.5*i,True); q=L.flat(C,(1,3.5*i,1.5*i),'FIR',Vector((0,0,.75*i)),'Plate','AUTO'); C.view_layer.update(); r=op(what='ALL',kind='NAIL'); x=joint('Stud','Plate'); ok('stud on a plate',r=={'FINISHED'} and x.way and x.use<=1,r,x and x.way and (x.way.size.key,x.toe),x and x.cannot()); x and x.way and ok('its page',paint(x))
clear(); a=bar('Beam','W:W8x18',14,0,0,1,False); c=bar('Cross','W:W8x18',6,0,0,1,False); c.rotation_euler.z=math.pi/2; C.view_layer.update(); c.location.z=1+a.dimensions.z; bar('Post','W:W8x31',4,0,0,1-a.dimensions.z/2-2*f,True); C.view_layer.update()
r=op(what='ALL',kind='NAIL'); x=joint('Beam','Cross'); ok('steel gets bolts',x.way and x.way.size.kind=='BOLT' and not x.fault,r,x.way and x.way.size.key); ok('steel page',paint(x)); y=joint('Beam','Post'); ok('no bolts in the end of a post','welded' in y.cannot() and not y.way,y.cannot()); ok('its page too',paint(y))
r=op(what='FIND',kind='NAIL',a='Beam',b='Cross'); ok('no nails in steel',r!={'FINISHED'},r)
clear(); bar('Post','LUMBER:4x4',4,0,0,2*f,True); q=L.flat(C,(1,1,.1),'CONCRETE',Vector((0,0,4*f+.05)),'Slab','AUTO'); C.view_layer.update(); x=joint('Post','Slab'); ok('concrete has no rules here','no published rules' in x.cannot(),x.cannot())
# the API
frame(); r=A.fasten('Joist','Post A','NAIL'); ok('API finds',r and r['use']<=1 and 'nail' in r['fasteners'],r); r=A.fasten(S.objects['Joist'],S.objects['Post B'],'BOLT:0.5',2); ok('API size',r['fasteners']=='2 x 1/2 in bolt',r); ok('in structure()',len([j for j in A.structure()['joints'] if j['fasteners']])==2)
for bad_one in (('Joist','Crate'),('Joist','Nope'),('Joist','Joist'),('Joist','Post A','GLUE'),('Joist','Post A','NAIL:16d',0)):
    try: A.fasten(*bad_one); ok('refuses '+str(bad_one),False)
    except A.SpecError as e: ok('refuses '+str(bad_one),True,str(e)[:80])
A.fasten('Joist','Post A',None); ok('API removes',J.find(S,('Joist','Post A')) is None); ok('clear',op(what='CLEAR')=={'FINISHED'} and len(s.joints)==0); near('as at first',solve().use,use,1e-6)
# speed with many joints
clear()
for k in range(12): bar(f'P{k}','LUMBER:4x4',5,-6*f+k*f,0,2.5*f,True)
bar('Long','LUMBER:2x10',13,-.5*f,-2.5*i,4*f,False); t=time.perf_counter(); op(what='ALL',kind='NAIL'); a=time.perf_counter()-t; t=time.perf_counter(); b=solve(); ok('twelve posts nailed',len(b.fixed)==12,a,time.perf_counter()-t)
# the version history
H=U.past(); ok('all versions',len(H)>=44 and H[0][0]==U.OWN['version'] and H[-1][0]=='0.1.0',len(H),H[0][:3]); ok('in order',all(U.number(a[0])>U.number(b[0]) and a[1]>=b[1] for a,b in zip(H,H[1:]))); ok('each has a date, a headline and lines',all(len(h[1])==10 and h[2] and h[3] for h in H),[h[0] for h in H if not (len(h[1])==10 and h[2] and h[3])])
ok('few at first',sum(r[0]=='STAGE' for r in U._history())==U.FEW); U.fold(None); ok('then all',sum(r[0]=='STAGE' for r in U._history())==len(H)); U.fold(None); old=[r[1] for r in U._history() if r[0]=='STAGE'][-1]; X.click(C,'NEWS',old); ok('one opens',next(r for r in U._history() if r[1]==old)[4]); X.click(C,'NEWS',old); ok('and closes',next(r for r in U._history() if r[1]==old)[4] is None)
own=C.preferences.addons[P].preferences.updates; ok('on the page',('TITLE',"Version History") in own.page()); fr=cv.Canvas(1.0)
for w in (300,460): X.form.panels(fr,[("H","設定",'TUNE',(.2,.6,.9),U._history()[1:])],'updates',w,1.0,Reg,(0,900))
ok('news of an update as before',len(U.news(open(os.path.join(os.path.dirname(U.__file__),'NEWS.md')).read(),(0,39,0)))>4)
print('BAD',bad)
