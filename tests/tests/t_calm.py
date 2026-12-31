# A weight moved about on a frame: the ground contact always settles, and nothing can stop the updates
import sys,bpy,importlib,random,time
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim'; g=lambda n: importlib.import_module(P+'.'+n); L=g('loads'); C=bpy.context; S=C.scene; st=g('statics')
from mathutils import Vector
bad=0
def ok(what,yes,more=''):
    global bad; bad+=not yes; print('  ok  ' if yes else '  NO  ',what,'' if yes else more)
f=.3048; d=.23495
for o in list(S.objects): bpy.data.objects.remove(o)
B=lambda n,l,x,z,s: L.bar(C,'LUMBER:2x10',Vector((x,0,z)),l*f,n,stands=s)
B('low',12,0,d/2,False)
for m,x in (('a',-1.6779),('b',1.6779)): B(m,4,x,d+2*f,True)
B('mid',12,0,d+4*f+d/2,False)
for m,x in (('c',-1.7113),('e',1.7113)): B(m,4,x,2*d+6*f,True)
w=L.flat(C,(.6,.6,.6),None,Vector((0,0,2*d+4*f+.3)),'W','WEIGHT')
turns=[]; old=st.Frame.factoring
def fac(self): turns.append(1); yield from old(self)
st.Frame.factoring=fac; random.seed(2); most=0; off=[]; t0=time.time(); n=0
while n<220 and time.time()-t0<80:
    w.location=(random.uniform(-2,2),random.choice((0,-.0098,.2)),random.uniform(3.05,3.25) if random.random()<.3 else random.uniform(1.95,2.0)); w.flow_load.mass=random.choice((100,408.2,408.2,2000,9000)); C.view_layer.update(); n+=1; turns.clear()
    b=L.work(S); most=max(most,len(turns))
    if L.now['fault'] or b.loose or abs(b.stood+b.carried)>2e-3*abs(b.carried): off.append((tuple(w.location),w.flow_load.mass,L.now['fault'],b and (b.loose,b.stood,b.carried)))
    if b:
        fr=b.frame; wrong=[z for k,z in ((k,fr.u[k,2]) for k in fr.beds) if (z>1e-6)==fr.rests[k] and abs(z)>1e-6]
        if wrong: off.append(('contact',max(map(abs,wrong)),len(turns)))
print('tried',n,'most turns',most,'in',round(time.time()-t0),'s'); ok('all settle',not off,off[:4]); ok('soon',most<=40,most)
# an error of any kind: the timer goes on, and the next change is worked out
bpy.ops.object.select_all(action='DESELECT'); real=L.building.Building.solving
def boom(self,*a,**k):
    raise AttributeError('no steps'); yield
def turn(): 
    for _ in range(4000):
        time.sleep(.004); r=L.tick()
        if r is None: return False
        if L.now['job'] is None and not L.now['touched']: return True
    return False
L.building.Building.solving=boom; w.location.x=.3; C.view_layer.update(); L.now['touched']=True; ok('goes on after an error',turn()); ok('says so',"no steps" in L.now['fault'],L.now['fault'])
L.building.Building.solving=real; w.location.x=.5; C.view_layer.update(); L.now['touched']=True; ok('works again',turn() and L.now['building'] is not None and not L.now['fault'],L.now['fault'])
rd=L._read; L._read=lambda s: 1/0; L.now['touched']=True; ok('goes on after an error in reading',L.tick() is not None); L._read=rd; L.now['touched']=True; ok('works again',turn() and L.now['building'] is not None)
print('BAD',bad)
