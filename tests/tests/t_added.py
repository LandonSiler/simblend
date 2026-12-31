"""Pages and panels that extensions add to the tabs, and the price calculator."""
import bpy, sys, json, os, importlib
bpy.ops.extensions.package_install_files(filepath=sys.argv[1],repo='user_default',enable_on_install=True)
P='bl_ext.user_default.flow_sim.'; bad=0
def ok(name,good,*more):
    global bad
    if not good: bad+=1
    print('  ok ' if good else '  BAD',name,*more)
near=lambda a,b,t=.01: abs(a-b)<=t*max(abs(b),1e-9)
A,E,L,X,V=(importlib.import_module(P+n) for n in ('added','extend','loads','extend_view','views'))
api=bpy.context.window_manager.flow_api
def raises(f,*a,**k):
    try: f(*a,**k)
    except (ValueError,TypeError): return True
    return False
ok('prices extension runs',E.is_on('flow_prices'),E.fault('flow_prices'))
R=sys.modules[E._name('flow_prices')]; Q=R.prices; S=api.settings('flow_prices')
# ---- pages
hits=[]
def rows(c): return [('TITLE',"One",'STATE'),('TEXT',"t"),('GOOD',"g"),('WARN',"w"),('FACT',"a","b"),('BIG',"1","x"),('SHARE',"s",.5,"5"),('ITEM',"i","n","v",'I'),('DO',[("B",'NOICON','D')]),
                     ('CHOICE',"c",[("a",True,'C')]),('SET',"waste"),('FIELD',"tax","","Tax","note"),('SLIDE',"waste"),('BUTTON',"Go",'wm.url_open',{'url':"x"})]
def click(c,w):
    hits.append(w)
    if w=='X': raise RuntimeError("boom")
    return (f"did {w}",w=='W')
for tab in A.TABS:
    n=api.add_page('flow_prices',tab,'t',"Test",rows,click=click,line=lambda c:"L",buttons=lambda c:[("Top",'NEXT','T',True)])
    ok('page in '+tab,any(p.id==n for p in A.pages(tab)) )
ok('one page for each name',len([p for p in A._pages if p.endswith(':t')])==1)
ok('unknown tab',raises(api.add_page,'flow_prices','NOPE','t','T',rows)); ok('no function',raises(api.add_page,'flow_prices','MODULES','t','T',[])); ok('no title',raises(api.add_page,'flow_prices','MODULES','t','',rows))
ok('unknown place',raises(api.add_panel,'flow_prices','MODULES','EDIT',rows))
one=A._pages['flow_prices:t']; plans=A._plans(one.key,one.rows,one.id,A.VIOLET,one.title); ok('all lines',len(plans)==1 and len(plans[0][4])==13,[r[0] for r in plans[0][4]])
from importlib import import_module
C=import_module(P+'canvas').Canvas; pen=C(1.0)
made=A.form.panels(pen,plans,'EXT:flow_prices',300,1.0,type('R',(),{'x':0,'y':0})(),(0,900))
for m in made: m[5](10,800,310)
acts={s[4] for s in pen.spots}; ok('drawn, with places to click',{'ADDED_DO','WRITE','DO','SLIDE'}<=acts and made[0][4]>200,acts,made[0][4])
do=next(s for s in pen.spots if s[4]=='ADDED_DO'); A.click(bpy.context,*do[4:6]); ok('a click arrives',hits==['I'] and A.now['note'][0]=='did I',hits)
A.click(bpy.context,'ADDED_DO',('flow_prices',one.id,'X')); ok('a mistake is told',A.now['note'][1] and 'boom' in A.now['note'][0])
A.form.put('EXT:flow_prices','waste','12'); ok('setting',near(S.waste,12)); S.waste=0
api.add_page('flow_prices','MODULES','bad',"Bad",lambda c:1/0); b=A._pages['flow_prices:bad']; p=A._plans(b.key,b.rows,b.id,A.VIOLET,b.title); ok('a broken page says so',p[0][4][0][0]=='WARN' and 'division' in p[0][4][0][1])
api.add_page('flow_prices','MODULES','bad',"Bad",lambda c:[('NOPE',1)]); b=A._pages['flow_prices:bad']; ok('an unknown line says so',"'NOPE'" in A._plans(b.key,b.rows,b.id,A.VIOLET,b.title)[0][4][0][1])
bpy.types.Scene.t_added=bpy.props.PointerProperty(type=S.__class__)
api.add_panel('flow_prices','CHEMISTRY','PART',lambda c:[('SET',"waste",'scene')],own=lambda name:bpy.context.scene.t_added)
r=A.panels('CHEMISTRY','PART'); ok('panel with settings of the scene',r[0][4][0][2]=='EXT:flow_prices:scene' and A.own('EXT:flow_prices:scene')==bpy.context.scene.t_added,r)
A.form.put('EXT:flow_prices:scene','waste','3'); ok('kept in the scene',near(bpy.context.scene.t_added.waste,3) and S.waste==0)
# ---- the menu always lists them, however low or many
def strip(tab):
    pen=C(1.0); top=A.strip(pen,0,0,250,1.0,tab,lambda w:0.0); return pen,top,[s[5] for s in pen.spots if s[4]=='ADDED'],{s[5] for s in pen.spots if s[4]=='ADDED_ROW'}
pen,top,seen,rows_=strip('STRUCTURE'); ok('menu lists all',seen==[p.id for p in A.pages('STRUCTURE')] and not rows_ and top>0,seen)
for k in range(20): api.add_page('flow_prices','STRUCTURE',f'n{k}',f"N{k}",lambda c:[('TEXT',"x")])
every=[p.id for p in A.pages('STRUCTURE')]; pen,top,seen,rows_=strip('STRUCTURE'); ok('many: leaves room, says there is more',0<len(seen)<len(every) and top<900*.45 and rows_=={1},len(seen),top,rows_)
met=set(seen)
for _ in every: A.click(bpy.context,'ADDED_ROW',1); met|=set(strip('STRUCTURE')[2])
ok('each can be reached',met==set(every) and strip('STRUCTURE')[3]=={-1},len(met),len(every))
state={'side':250.0,'rail':0.0,'rail_most':0.0}; pen=C(1.0); ok('a menu that fits',A.reel(pen,state,250,0,300,200,1.0)==0 and not state['rail_most']); A.reel(pen,state,250,0,300,500,1.0)
strip('STRUCTURE'); f=A.now['first']; ok('wheel over the extensions',A.roll(state,(10,20),-90) and A.now['first']==f-1); ok('wheel over the rest',A.roll(state,(10,800),90) and state['rail']==90 and not A.roll(state,(400,800),90)); A.roll(state,(10,800),900); ok('and it ends',state['rail']==200)
for k in range(20): A._pages.pop(f'flow_prices:n{k}')
A.now['first']=0
# every entry of each menu, in views of any height
def menu(high,make,state,name):
    out,state[name]=set(),0.0
    for _ in range(150):
        pen=C(1.0); make(pen,high); out|={(s[4],s[5]) for s in pen.spots}
        if any(s[1]<-1 or s[3]>high for s in pen.spots): return {'outside'}
        state[name]+=8
    state[name]=0.0; return out
Lo,Mo,Ch=[sys.modules[P+n] for n in ('loads_view','modules_view','chem_view')]
for high in (190,260,400,1000):
    r=menu(high,lambda pen,h: Lo._rail(pen,None,0,0,246,h,1.0,False),Lo.now,"scroll"); ok(f'structure {high}',{('VIEW',v[0]) for v in Lo.VIEWS}|{('ADDED','flow_prices:cost')}<=r,r)
    r=menu(high,lambda pen,h: Mo._rail(pen,0,0,206,h,1.0),Mo.now,'rail'); ok(f'modules {high}',{('CHAPTER',v[0]) for v in Mo.CHAPTERS}|{('ADDED',p.id) for p in A.pages('MODULES')[:1]}<=r,r)
    r=menu(high,lambda pen,h: Ch._rail(pen,0,0,224,h,1.0),Ch.now,'rail'); ok(f'chemistry {high}',{('GROUP',v[0]) for v in Ch._entries() if not v[5]}|{('ADDED',p.id) for p in A.pages('CHEMISTRY')[:1]}<=r,r)
# ---- a field shows what counts while it is 0
one=A._pages['flow_prices:cost']; shown=[r for p in A._plans(one.key,one.rows,one.id,A.VIOLET,one.title) for r in p[4] if r[0]=='FIELD' and r[1].startswith('own_')]
ok('fields show the listed price',shown and all(len(r)>5 and r[5] for r in shown) and next(r[5] for r in shown if r[1]=='own_STEEL')==f"{Q.LIST['STEEL'].value*Q.moved(Q.LIST['STEEL'],R.table()['series'])[0]:.2f}",[r[5:] for r in shown])
A.form.put('EXT:flow_prices','own_STEEL','2.5'); ok('own price',near(S.own_STEEL,2.5)); A.form.put('EXT:flow_prices','own_STEEL',''); ok('emptied goes back',S.own_STEEL==0)
# ---- opening and closing
A.open_('flow_prices:cost'); ok('open',A.page('FlowStructureTree') is not None and A.page('FlowModuleTree') is None); sys.modules[P+'loads_view'].go('RESULT'); ok('its own pages close it',A.page('FlowStructureTree') is None)
# ---- what things cost, against numbers worked out by hand
def piece(m,size,kg=0,volume=None): return {'material':m,'size':size,'kg':kg,'volume':volume if volume is not None else size[0]*size[1]*size[2],'label':m}
ft,inch,lb=.3048,.0254,.45359237
c=Q.cost(piece('FIR',[12*ft,9.25*inch,1.5*inch])); ok('2x10, 12 ft',near(c.value,29.98,1e-6),c.how)
c=Q.cost(piece('FIR',[10.5*ft,9.25*inch,1.5*inch])); ok('the next longer board',near(c.value,29.98,1e-6),c.how)
c=Q.cost(piece('FIR',[8*ft,3.5*inch,3.5*inch])); ok('post',near(c.value,19.68,1e-6),c.how)
c=Q.cost(piece('FIR',[12*ft,8*ft,1.5*inch])); ok('deck of 18 2x6',near(c.value,18*15.09,1e-6),c.how)
c=Q.cost(piece('FIR',[30*ft,9.25*inch,1.5*inch])); ok('longer than any',near(c.value,52.17/20*30,1e-6),c.how)
c=Q.cost(piece('FIR',[12*ft,9.25*inch,1.5*inch]),2.0); ok('own price a board foot',near(c.value,40,1e-6),c.how)
c=Q.cost(piece('FIR',[10*ft,3*inch,2*inch])); ok('odd size by volume',near(c.value,5*29.98/20,1e-6) and '2x10' in c.how,c.how)
c=Q.cost(piece('PINE',[12*ft,9.25*inch,1.5*inch])); ok('no price, none made up',c.value is None and near(c.count,20,1e-6))
c=Q.cost(piece('PINE',[12*ft,9.25*inch,1.5*inch]),1.5); ok('typed',near(c.value,30,1e-6))
c=Q.cost(piece('STEEL',[1,1,1],100*lb)); ok('steel',near(c.value,133.65,1e-6),c.how)
c=Q.cost(piece('CONCRETE',[9*ft,3*ft,1*ft])); ok('a cubic yard',near(c.value,162.5,1e-6),c.how)
c=Q.cost(piece('BLOCK',[16*ft,8*ft,8*inch])); ok('96 square ft... 144 blocks',c.count==144 and near(c.value,144*1.875),c.how)
c=Q.cost(piece('BRICK',[8*ft,8*ft,4*inch])); ok('432 bricks in 64 square ft',c.count==432,c.how)
c=Q.cost(piece('PLA',[.1,.1,.1],.5)); ok('half a kilo',near(c.value,18.995,1e-4),c.how)
def cut(rows,kerf=0,typed=0): return Q.buy([(dict(piece(m,[l*ft,w*inch,1.5*inch]),name=n),typed,1.0) for n,l,m,w in rows],kerf/12)
def got(g): return Q.tally(c[0] for c in g[0]['cuts'])
g=cut([('a',12,'FIR',9.25),('b',12,'FIR',9.25),('c',4,'FIR',9.25),('d',4,'FIR',9.25)]); ok('two 4 ft from one 8 ft',got(g)=={12:2,8:1} and near(g[0]['cost'],79.47,1e-6) and near(g[0]['alone'],98.98,1e-6),g)
h=Q.shared(Q.shares(g)['c']); ok('a 4 ft piece is 4 ft long','4 ft long' in h.how and '8 ft board' in h.how and near(h.value,9.755,1e-6),h.how); ok('alone too','4 ft long' in Q.cost(piece('FIR',[4*ft,9.25*inch,1.5*inch])).how)
g=cut([(str(k),4,'SPF',3.5) for k in range(6)]); ok('six 4 ft from two 12 ft',got(g)=={12:2} and near(g[0]['cost'],11.5,1e-6),g)
g=cut([(str(k),4,'FIR',9.25) for k in range(6)]); ok('or three 8 ft where that is cheaper',got(g)=={8:3} and g[0]['few'][1]=={12:2})
for loss in (.02,.1,.125): g=cut([(str(k),4,'FIR',9.25) for k in range(2)],loss); ok(f'a cut takes {loss} in',got(g)=={10:1},got(g))
g=cut([(str(k),7.9,'SPF',3.5) for k in range(2)],.1); ok('then two boards',got(g)=={8:2}); ok('own price',near(cut([('a',4,'PINE',3.5),('b',4,'PINE',3.5)],0,1.5)[0]['cost'],8,1e-6)); ok('no price, no list',not cut([('a',4,'PINE',3.5)]) and not cut([('a',30,'FIR',3.5)]))
c=Q.cost(piece('GLULAM',[10*ft,10.5*inch,5.5*inch])); ok('glulam by the foot',near(c.value,251.5,1e-3),c.how)
ok('all materials are in the list',set(Q.LIST)==set(sys.modules[P+'masses'].MATERIALS)|set(sys.modules[P+'theory'].PLASTICS))
ok('every price has a source and a date',all(p.value is None or p.link.startswith('https://') and p.source and len(p.date)==7 for p in Q.LIST.values()))
# ---- the index
answer={'status':'REQUEST_SUCCEEDED','Results':{'series':[{'seriesID':'WPU101704','data':[{'year':'2026','period':'M13','value':'999'},{'year':'2026','period':'M11','value':'330'},{'year':'2026','period':'M10','value':'-'},{'year':'2026','period':'M05','value':'300'}]},{'seriesID':'EVIL','data':[{'year':'2026','period':'M01','value':'5'}]}]}}
t=Q.read(answer); ok('read',t=={'WPU101704':{'2026-11':330.0,'2026-05':300.0}},t)
ok('moved by 10%',near(Q.moved(Q.LIST['STEEL'],t)[0],1.1) and Q.moved(Q.LIST['STEEL'],t)[1]=='2026-11')
ok('newer than the index',Q.moved(Q.LIST['ALUMINIUM'],{'WPU102501':{'2026-11':3.}})==(1.0,None)); ok('no month, no change',Q.moved(Q.LIST['MILD'],t)==(1.0,None)); ok('plastic stays',Q.moved(Q.LIST['PLA'],t)==(1.0,None))
for junk in (None,{},[],{'status':'REQUEST_NOT_PROCESSED','message':['too many']},{'status':'REQUEST_SUCCEEDED','Results':{'series':[]}}): ok('junk',raises(Q.read,junk))
# a server of our own in the place of the bureau
import http.server,threading
asked=[]
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        asked.append((dict(self.headers),json.loads(self.rfile.read(int(self.headers['Content-Length'])))))
        body=json.dumps(answer).encode(); self.send_response(200); self.send_header('Content-Length',str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self,*a): pass
srv=http.server.HTTPServer(('127.0.0.1',0),H); threading.Thread(target=srv.serve_forever,daemon=True).start(); R.ASK=f'http://127.0.0.1:{srv.server_port}/'
os.environ['no_proxy']='127.0.0.1'
if bpy.app.online_access:
    R.update(); R._now['thread'].join(20); R._wait(); ok('update',R.table()['series']==t and not R._now['fault'],R._now['fault'])
    ok('it asks for the indexes and tells nothing else',asked and set(asked[0][1])=={'seriesid','startyear','endyear'} and asked[0][1]['seriesid']==Q.series() and 'siler' not in str(asked).lower(),asked[0] if asked else None)
    R._now['table']=None; ok('kept on disk',R.table()['series']==t)
    R.ASK='http://127.0.0.1:9/'; R.update(); R._now['thread'].join(20); R._wait(); ok('a failure keeps the prices',R._now['fault'] and R.table()['series']==t,R._now['fault'])
else:
    said=R.update(); ok('offline, it says so and asks nobody',said[1] and not asked and not R.working(),said)
    R._now['answer']=t; R._now['thread']=threading.Thread(target=lambda:None); R._now['thread'].start(); R._now['thread'].join(); R._wait(); ok('answer kept on disk',R.table()['series']==t)
    os.environ['T_WORK']='1'; R._work(('2026','2026')); ok('its own question',R._now['answer']==t and asked[0][1]['seriesid']==Q.series(),R._now['answer'])
    R.ASK='http://127.0.0.1:9/'; R._work(('2026','2026')); ok('a failure is text',isinstance(R._now['answer'],str),R._now['answer'])
srv.shutdown()
# ---- a structure
bpy.ops.flow_sim.load_example('EXEC_DEFAULT',kind='FRAME'); L.work(bpy.context.scene)
f=R.count(); ok('frame',len(f['rows'])==len(api.pieces()['pieces'])==9 and not f['missing'],f['sum'])
steel=sum(p['kg'] for p in api.pieces()['pieces'] if p['material']=='STEEL')/lb; want=steel*1.3365*1.1+next(p['volume'] for p in api.pieces()['pieces'] if p['material']=='CONCRETE')/.764554858*162.5
ok('total by hand, with the index',near(f['sum'],want,1e-6),want)
S.tax=10; S.waste=5; g=R.count(); ok('waste and tax',near(g['sum'],f['sum']*1.05,1e-5) and near(g['tax'],g['sum']*.1,1e-5)); S.tax=S.waste=0
S.own_STEEL=2; ok('own price wins over the index',near(next(c.value for p,c,_v in R.count()['rows'] if p['material']=='STEEL' and p['name']=='Column'),next(p['kg'] for p in api.pieces()['pieces'] if p['name']=='Column')/lb*2,1e-5)); S.own_STEEL=0
page=R._rows(bpy.context); ok('page',{'BIG','ITEM','SHARE','FIELD'}<={r[0] for r in page})
c=next(p for p in A._pages.values() if p.name=='cost'); pl=A._plans(c.key,c.rows,c.id,A.VIOLET,c.title); ok('page has no mistake',len(pl)==5,[q[0] for q in pl])
o=bpy.context.scene.objects['Column']; R._click(bpy.context,('PIECE','Column')); ok('click selects',bpy.context.view_layer.objects.active==o)
pn=A.panels('STRUCTURE','EDIT'); ok('panel of the piece',pn and pn[0][0]=="What it costs",pn and pn[0][4][0])
import time as T; a=T.perf_counter(); [R._rows(bpy.context) for _ in range(20)]; print('page ms',(T.perf_counter()-a)*50)
# ---- turned off, all of it goes
E.switch('flow_prices',False); ok('off takes out all',not any(p.key=='flow_prices' for p in A._pages.values()) and not A.panels('STRUCTURE','EDIT') and not A.panels('CHEMISTRY','PART') and not A._owns)
E.switch('flow_prices',True); ok('on again',[p.id for p in A.pages('STRUCTURE')]==['flow_prices:cost'])
print('BAD',bad)
