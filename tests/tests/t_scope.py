import sys,bpy,importlib,math,numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; mo=M.model; C=bpy.context; S=C.scene; net=S.flow_net; bad=0; V=M.scope_view; sg=M.signals
def ck(n,ok,x=''):
    global bad; bad+=not ok; print('  ok ' if ok else '  FAIL',n,x)
def clear():
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; S.frame_set(1); M.clear(C); net.scope.traces.clear(); net.time_scale=1; net.frames=40
def tr(*r):
    net.scope.traces.clear()
    for n,w in r: t=net.scope.traces.add(); t.part=bpy.data.objects[n]; t.show=w
# before there is anything to measure
clear(); from importlib import import_module
Cv=import_module('bl_ext.user_default.flow_sim.canvas').Canvas; ck('nothing yet',V._nothing(C))
for w in range(180,2300,190):
    for h in (120,200,340,900):
        c=Cv(1.0); V._first(c,0,0,w,h,1.0); ck(f'first {w} {h}',all(s[0]>=-1 and s[1]>=-1 and s[2]<=w+1 and s[3]<=h+1 for s in c.spots) and (len(c.spots)==3 or w<=560 or h<210),[s[:4] for s in c.spots])
for k,one in enumerate(V.FIRST):
    clear(); V.begin(C,k); ck('built '+one[0],len(mo.parts_in(S))>3 and not V._nothing(C) and net.scope.view==one[5])
clear()
# colors
q=sg.sort_out({'G':'GENERATOR','a':'CABLE','P':'PWM','b':'CABLE','F':'FUSE','c':'CABLE','R':'RESISTOR','d':'CABLE','C':'CAPACITOR','L':'LOAD'},[('G',0,'a',0),('a',0,'P',0),('P',1,'b',0),('b',0,'F',0),('F',1,'c',0),('c',0,'R',0),('R',1,'d',0),('d',0,'C',0),('d',0,'L',0)])
ck('one signal per stretch',q['G']==q['a']==(0,0) and q['P']==(0,1) and q['b']==q['c']==q['F']==(1,1) and q['R']==(1,2) and q['C']==q['L']==q['d']==(2,2),q)
import colorsys
ck('all tones differ',len(set(sg.TONES))==8)
# scale
for v in ((0,120),(-50,71),(-3,3),(-7,0),(0,0),(-0.02,1),(-49.7,71),(-100,3)):
    for n in (2,4,8):
        st,b=M.scope.scale_of([np.array(v,float)],n); ck(f'scale {v} {n}',b<=v[0]+.03*(v[1]-v[0]) and b+n*st>=v[1]-1e-9 and abs(b/st-round(b/st))<1e-9 and (v==(0,0) or (v[1]-v[0])/(n*st)>.15),(st,b))
# coil: across goes negative, out stays positive, in = across + out
clear(); X.BUILD['STEP DOWN'](C); R=bpy.data.objects['Step Down Resistor']; R.flow_part.role='INDUCTOR'; R.flow_part.millihenries=3; C.view_layer.update(); M.run(C); f=net.electric_field; d,i=M.scope._close_up(f); k=list(f['flow_part_names']).index('Step Down Resistor'); ck('four columns',d.shape[2]==4); a,b,c=(d[:,k,j] for j in(0,2,3)); ck('coil',a.min()<-20 and c.min()>40 and np.abs(b-c-a).max()<1e-6,(a.min(),a.max(),c.min(),c.max()))
tr(('PWM Switch','VOLTS'),('Step Down Resistor','INPUT'),('Step Down Resistor','OUTPUT'),('Step Down Resistor','VOLTS'),('Step Down Resistor','AMPS'),('Filter Capacitor','RIPPLE'))
ck('view',net.scope.view=='CLOSE'); p=V.picture(C); ck('lanes',[l[0] for l in p.lanes]==['VOLTS','RIPPLE','AMPS'] and p.title=='WAVES  20 KHZ',(p.title,p.note,p.foot)); t={(x.name,x.what):x for x in p.traces}
ck('words',t['Step Down Resistor','VOLTS'].across and t['Step Down Resistor','VOLTS'].dashed and 'ground' in t['Step Down Resistor','OUTPUT'].words and 'negative voltage is correct' in V._why(t['Step Down Resistor','VOLTS']))
fs=sg.of_field(f); ck('trace = cable color',t['PWM Switch','VOLTS'].signal==fs['PWM Cable'][0] and t['Step Down Resistor','OUTPUT'].signal==fs['Filter Cable'][0]!=fs['PWM Cable'][0])
# the waves run steadily, and one wave later all is as before
def snap(): x=V.picture(C).traces[0]; return x
S.frame_set(10); a=snap(); S.frame_set(34); b=snap(); ck('one wave a second',np.allclose(np.interp(np.linspace(0,.9,99),a.x,a.values),np.interp(np.linspace(0,.9,99),b.x,b.values),atol=1e-3)); S.frame_set(16); c=snap(); g=np.linspace(0,.6,400); sh=.25/net.scope.waves; ck('it moves',np.abs(np.interp(g+sh,a.x,a.values)-np.interp(g,c.x,c.values)).mean()<1,np.abs(np.interp(g+sh,a.x,a.values)-np.interp(g,c.x,c.values)).mean())
# roll: one pen, even steps
net.scope.view='ROLL'; pens=[]
for fr in range(1,41): S.frame_set(fr); pens.append(V.picture(C).pen)
ck('pen steps are even',np.ptp(np.diff(pens))<1e-9 and pens[0]==0,pens[:3]); net.scope.span=.5; S.frame_set(30); p=V.picture(C); ck('then it stays',p.pen==V.PEN and len(p.traces[0].x)<14 and p.traces[0].x[-1]<=V.PEN+1e-9,(p.pen,len(p.traces[0].x),p.ticks)); net.scope.span=4
net.scope.view='RUN'; S.frame_set(20); p=V.picture(C); ck('whole run',abs(p.pen-19/39)<1e-9 and p.traces[0].later is not None)
S.frame_set(1); r=M.scope.lines(C); ck('in is in',abs(r[2][1][2][5]-r[2][3][2][5]-r[2][2][2][5])<1e-3,[x[2][5] for x in r[2]])
# coloring
net.electric_color='SIGNAL'; pts=np.empty(len(f.data.vertices)*4,'f'); f.data.attributes['flow_color'].data.foreach_get('color',pts); pts=pts.reshape(-1,4)[:f['flow_points'] if 'flow_points' in f else None,:3]; own=np.array(f['flow_point_signals'][:]); 
n=len(own); pt=np.empty(len(f.data.vertices),'i'); f.data.attributes['flow_part'].data.foreach_get('value',pt)
for nm in ('Main Cable','PWM Cable','Filter Cable'):
    kk=list(f['flow_part_names']).index(nm); col=pts[:n][pt[:n]==kk].mean(0); ck('cable '+nm,np.allclose(col/col.max(),sg.LIGHTS[fs[nm][0]]/sg.LIGHTS[fs[nm][0]].max(),atol=.06),col)
for m in ('POTENTIAL','FLOW','LOSS','SIGNAL'): net.electric_color=m
# live
clear(); X.BUILD['STEP DOWN'](C); C.view_layer.update(); net.live=True; S.frame_end=60; M.live.refresh(S); ck('live view',net.scope.view=='CLOSE'); M.scope.places=lambda:[1]; run=M.live._run
def closer(fr):
    S.frame_set(fr); M.live._follow(S,None)
    while run.look_closer(S,fr-1,1): pass
closer(1); M.live._playing=lambda:True
for fr in range(2,40): closer(fr)
ck('looks',5<len(run.waves)<=40 and all(a[0]<b[0] for a,b in zip(run.waves,run.waves[1:])) or len(run.waves)>=2,[w[0] for w in run.waves]); p=V.picture(C); ck('live picture',p.title.startswith('WAVES') and p.traces[0].x.min()<.01 and abs(p.traces[0].x.max()-V.PEN)<1e-6 and np.all(np.diff(p.traces[0].x)>=-1e-9),(p.traces[0].x.min(),p.traces[0].x.max()))
S.frame_set(3); M.live._follow(S,None); V.picture(C); net.scope.view='RUN'; run.compute(5); a=V.picture(C).pen; run.compute(10); ck('bar stays while it works ahead',V.picture(C).pen==a,a); net.scope.view='ROLL'; V.picture(C)
bpy.data.objects['PWM Switch'].flow_part.duty=30; M.live.refresh(S); V.picture(C); net.slow=True; net.slow_frame=3; M.live._slow(S,None); net.scope.view='CLOSE'; M.live._show(S,True); p=V.picture(C); print(p if isinstance(p,str) else (p.title,p.note)); net.slow=False
# nothing chosen, DC only, AC
net.live=False; clear(); X.BUILD['ELECTRICITY'](C); C.view_layer.update(); C.view_layer.objects.active=None; M.run(C); print(V.picture(C)); C.view_layer.objects.active=[o for o in mo.parts_in(S) if o.flow_part.role=='LOAD'][0]
for v in ('ROLL','RUN','CLOSE'): net.scope.view=v; p=V.picture(C); print(v,p if isinstance(p,str) else (p.title,p.note,p.foot,len(p.ticks)))
bpy.ops.flow_sim.capture(); p=V.picture(C); ck('short look',p.title=='CLOSE LOOK',p.title)
clear(); X.BUILD['AC BACKUP'](C); C.view_layer.update(); M.run(C); p=V.picture(C); ck('ac',p.title=='WAVES  60 HZ',(p.title,p.note)); 
import csv,io; rows=list(M.display.export_rows(net.electric_field)); ck('csv',rows[0][-2:]==['in_volts','out_volts'] and len(rows[0])==len(rows[1]),rows[0])
print('BAD',bad)
