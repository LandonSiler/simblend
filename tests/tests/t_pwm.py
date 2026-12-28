import sys,bpy,importlib,math,numpy as np
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
M=importlib.import_module('bl_ext.user_default.flow_sim'); X=M.examples; mo=M.model; C=bpy.context; net=C.scene.flow_net; bad=0
def ck(n,got,want,tol=.01):
    global bad
    ok=abs(got-want)<=tol*max(abs(want),1e-9); bad+=not ok; print('  ok ' if ok else '  FAIL',n,f'got {got:.6g} want {want:.6g}')
def clear():
    [bpy.data.objects.remove(o) for o in list(bpy.data.objects)]; C.scene.frame_set(1); M.clear(C); net.time_scale=1; net.frames=30; net.substeps=1; net.contact_ohms=1e-6
def chain(steps,src):
    clear(); X.box(C,'G','GENERATOR',(0,0,0),(1,1,1),**{'volts':120,'max_amps':100,'inner_ohms':.001,**src}); x=.5
    for k,(n,role,kw,up) in enumerate(steps):
        w=X.tube(C,f'w{k}','CABLE',[(x,0,0),(x+1,0,0)],.05,diameter=8); 
        if up: X.box(C,n,role,(x+.5,.55,0),(.3,1,.3),**kw); x+=1-.02 if 0 else 1
        else: X.box(C,n,role,(x+1.5,0,0),(1,1,1),**kw); x+=2
def go(t):
    print('==',t); C.view_layer.update(); s=M.run(C); [print('   ',*r) for r in M.check.rows(net)]; print('   unsettled',s.unsettled); return s
def row(s,n,f=-1): return dict(zip(mo.COLUMNS,s.record['ELECTRIC']['table'][f][list(s.parts['ELECTRIC']).index(n)]))
def scope_of(s,n):
    f=net.electric_field; d,(st,dt,hz,at)=M.scope._close_up(f); return d[:-1,list(s.parts['ELECTRIC']).index(n)],hz
# bare lamp, 40%: power is D V2/R
chain([('P','PWM',dict(duty=40),0),('L','LOAD',dict(volts=120,watts=600),0)],{}); s=go('lamp'); ck('lamp W',row(s,'L')['watts'],.4*600); ck('avg V',row(s,'L')['pot'],48); ck('in=out',row(s,'G')['watts'],row(s,'L')['watts'],.01)
d,hz=scope_of(s,'L'); ck('trace mean V',d[:,0].mean(),48); ck('trace max',d[:,0].max(),120); ck('hz',hz,20000)
# RC: 120->50 at 1 A
R=.5*70/1; C_=1*.5/(20000*.5)
def rc(cap=C_,**k): chain([('P','PWM',dict(duty=50),0),('R','RESISTOR',dict(resistance=R),0),('C','CAPACITOR',dict(microfarads=cap*1e6,rated_volts=100,ripple_volts=.5),1),('L','LOAD',dict(volts=50,watts=50),0)],k)
rc(); s=go('RC'); ck('V',row(s,'L')['pot'],50,.01); ck('R heat',row(s,'R')['watts'],70,.01); ck('ripple',row(s,'C')['ripple'],.5,.03); ck('energy',row(s,'G')['watts'],sum(row(s,p)['loss'] for p in ('P','w0','w1','w2','w3','R','C') if p in s.parts['ELECTRIC'])+50,.01)
d,hz=scope_of(s,'C'); ck('trace V',d[:,0].mean(),50); ck('trace ripple',np.ptp(d[:,0]),row(s,'C')['ripple'],.05)
rc(C_/4); s=go('RC small cap'); ck('ripple',row(s,'C')['ripple'],2,.03)
# LC buck 1A
D=(50+.7)/(120+.7); I=.3; f=20000; L=(120-50)*D/(f*I); Cc=I/(8*f*.05)
def lc(watts=50,Lk=1): chain([('P','PWM',dict(duty=D*100),0),('K','INDUCTOR',dict(millihenries=L*1000*Lk,coil_ohms=.001),0),('C','CAPACITOR',dict(microfarads=Cc*1e6,rated_volts=100,ripple_volts=.05),1),('L','LOAD',dict(volts=50,watts=watts),0)],{})
lc(); s=go('LC'); ck('V',row(s,'L')['pot'],50,.01); print('  loss',row(s,'P'),row(s,'G')['watts']); ck('ripple',row(s,'C')['ripple'],.05,.05); ck('energy',row(s,'G')['watts'],50+.7*(1-D)*1,.01)
d,hz=scope_of(s,'C'); ck('trace V',d[:,0].mean(),50); ck('trace ripple',np.ptp(d[:,0]),row(s,'C')['ripple'],.06); d,_=scope_of(s,'K'); ck('L ripple A',np.ptp(d[:,1]),.3,.05)
lc(5,.5); s=go('LC discontinuous'); v=row(s,'L')['pot']; d,hz=scope_of(s,'C'); ck('DCM mean trace',d[:,0].mean(),v,.03); print('   V',v)
for fr in (1,3,20):
    M.scope.capture(C,fr); d,_=scope_of(s,'C'); k,_=scope_of(s,'K'); print('   at',fr,d[:,0].mean(),d[0,0],d[-1,0],'L',k[:,1].min(),k[:,1].max(),k[:,1].mean(), row(s,'C',fr-1)['pot'],row(s,'K',fr-1)['flow'])
# motor
chain([('P','PWM',dict(duty=50),0),('Mo','MOTOR',dict(volts=60,watts=200),0)],{}); s=go('motor'); print('  ',row(s,'Mo')); ck('motor V',row(s,'Mo')['pot'],60-.35,.01)
# LED via R
chain([('P','PWM',dict(duty=25),0),('R','RESISTOR',dict(resistance=440),0),('E','LED',dict(led_amps=.02),0)],{'volts':12}); s=go('led'); ck('led avg A',row(s,'E')['flow'],.25*.02,.02)
# duty 0, 100
for du,v in ((0,0),(100,120)):
    chain([('P','PWM',dict(duty=du),0),('L','LOAD',dict(volts=120,watts=600),0)],{}); s=go(f'duty {du}'); ck('V',row(s,'L')['pot']+1,v+1,.01)
# from a rectifier
chain([('Q','RECTIFIER',dict(smoothing=5000),0),('P','PWM',dict(duty=50),0),('R','RESISTOR',dict(resistance=60),0),('C','CAPACITOR',dict(microfarads=100,rated_volts=200),1),('L','LOAD',dict(volts=50,watts=50),0)],dict(power_type='AC')); s=go('from AC'); vi=row(s,'Q')['pot']; ck('V',row(s,'L')['pot'],vi*.5*50/(60+.5*50),.01); print('  ripple',row(s,'C')['ripple'],row(s,'Q')['ripple'])
d,hz=scope_of(s,'C'); ck('trace V',d[:,0].mean(),row(s,'L')['pot'],.01)
net.scope.follow='WAVES'; M.scope.capture(C,20); d,hz=scope_of(s,'Q'); ck('waves hz',hz,60); ck('Q ripple',np.ptp(d[:,0]),row(s,'Q')['ripple'],.15)
print('BAD',bad)
