exec(open('/tmp/t/t_api.py').read().split('d=A.describe()')[0])
import importlib,math
D_='bl_ext.user_default.flow_sim'; g=lambda n:importlib.import_module(D_+'.'+n); M=importlib.import_module(D_)
st,cn,bv,mv,gd=[g(n) for n in ('start','canvas','bench_view','modules_view','guide')]; C=bpy.context; S=C.scene
def lay(w,h):
    c=cn.Canvas(1.0); st.now['clock']+=3; st.lay(c,(0,0,w,h),1.0); return c
for w in range(200,2400,170):
    for h in (180,260,420,900):
        c=lay(w,h); ck(f'finite {w} {h}',all(math.isfinite(v[0]) and math.isfinite(v[1]) for v in c.tris+c.ends))
        ck(f'inside {w} {h}',all(-3<=s[0] and s[2]<=w+3 for s in c.spots),[s[:4] for s in c.spots if s[0]<-3 or s[2]>w+3])
        if w>600 and h>=260: ck(f'all {w} {h}',len(c.spots)==8 and min(s[1] for s in c.spots)>=-2 and max(s[3] for s in c.spots)<=h+2,[(s[1],s[3]) for s in c.spots])
for k,row in enumerate(st.CARDS):
    ck('icon '+row[0],row[2] in cn.ICONS)
    for o in list(S.objects): bpy.data.objects.remove(o)
    st.click('CARD',k); ck('built '+row[0],len(S.objects)>3 and not st.now['note'],st.now['note'])
for t in st.MORE: ck('icon '+t[0],t[1] in cn.ICONS)
ck('icons',all(bv.ROW_ICONS[r[0]] in cn.ICONS for r in bv.ROWS) and all(mv.ICONS[r[0]] in cn.ICONS for r in mv.CHAPTERS))
print('BAD',bad)
