"""The oscilloscope goes on while a knob is turned, in an endless run with its own clock."""
exec(open('/tmp/t/t_own.py').read().split("PICK=(10,6)")[0])
clock.forced=True; scope=m('scope'); scope.places=lambda:[1]; scope.redraw=lambda:None; sv=m('scope_view')
def pict():
    f=net.electric_field; w=scope.channels(C,f); return w if isinstance(w,str) else sv.picture(C)
def pic():
    p=sv.picture(C) if 0 else pict(); return p if isinstance(p,str) else p.traces
def hand(k,role,key,values,view,every=0.016,extra=()):
    """Turn as a mouse does, with a tick and a picture as often as Blender gives them."""
    scene(k,*extra); settle(); net.scope.view=view; clock.start(); lamp=[o for o in S.objects if o.flow_part.role in('LED','LOAD','TANK','RESISTOR')][0]; lamp.select_set(True); C.view_layer.objects.active=lamp; seen=[]
    o=[o for o in S.objects if o.flow_part.role==role][0]
    end=time.perf_counter()+1.5
    while time.perf_counter()<end: clock.beat(); live.tick(); time.sleep(.004)
    f0=clock.frame(S); n=0; t0=time.perf_counter(); frames=[]; wave=set(); last=None; gaps=[]; lastt=t0
    while time.perf_counter()<t0+2.5:
        (live.hold() if key in live.TURNS else None); live.turn(C,o,key,values[0]+(values[1]-values[0])*(.5-.5*math.cos(n/25)),n==0); n+=1
        clock.beat(); live.tick(); f=clock.frame(S)
        if f!=last: gaps.append(time.perf_counter()-lastt); lastt=time.perf_counter(); last=f
        wave.add(id(live._run.waves[-1][1]) if live._run.waves else None); time.sleep(.004)
        if n%8==0:
            p=pic(); seen.append(p if isinstance(p,str) else [round(float(t.values[-1]),4) if view=='ROLL' else round(float(t.mean),4) for t in p])
    gaps.append(time.perf_counter()-lastt); T=time.perf_counter()-t0
    print(R[k],role,view,f'frames {f0}->{clock.frame(S)} of {24*T:.0f}, {n} steps, longest wait {max(gaps)*1000:.0f} ms, closer looks {len(wave)}',lamp.name,len({str(x) for x in seen}),'values of',len(seen),seen[::max(len(seen)//5,1)][:5],flush=True)
    share=(clock.frame(S)-f0)/(24*T); clock.stop(); return share,max(gaps),len(wave),len({str(x) for x in seen})/max(len(seen),1)
for a in ((2,'POTENTIOMETER','position',(0,90),'ROLL'),(2,'POTENTIOMETER','position',(0,90),'CLOSE'),(12,'PWM','duty',(20,70),'ROLL'),(12,'PWM','duty',(20,70),'CLOSE'),(14,'VALVE','opened',(20,90),'ROLL'),(2,'RESISTOR','resistance',(200,900),'ROLL'),(2,'RESISTOR','resistance',(200,900),'CLOSE'),(10,'RESISTOR','resistance',(200,900),'ROLL'),(2,'POTENTIOMETER','position',(10,90),'ROLL',.016,(0,4,10,12,6))):
    try: s=hand(*a); ok(s[0]>.7 and s[1]<.3 and (a[4]=='ROLL' or s[2]>5) and (s[3]>.3 or a[1]=='VALVE'),f'goes on while turned {s}')
    except IndexError as e: print('none',a)
# under the hand a value is the one that it has after letting go, also coming back from nothing
scene(2); settle(); clock.start(); o=[o for o in S.objects if o.flow_part.role=='POTENTIOMETER'][0]; k=[p.obj.name for p in live._run.points['ELECTRIC'].parts].index('LED')
def volts(v,hold):
    end=time.perf_counter()+(.35 if hold else 1.5); live.hold() if hold else None; live.turn(C,o,'position',v) if hold else None
    while time.perf_counter()<end:
        if hold: live.hold()
        clock.beat(); live.tick(); time.sleep(.004)
    return float(live._run.records['ELECTRIC']['table'][live._spot(S)][k][0])
a=[volts(v,True) for v in (50,0,30,0,80)]; b=volts(80,False); ok(a[1]<.05 and a[3]<.05 and .5<a[2]<a[0]<a[4] and abs(a[4]-b)<1e-3,f'follows the hand at once {a} {b}'); clock.stop()
print('BAD',bad)
