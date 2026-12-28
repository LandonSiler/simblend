exec(open('/tmp/t/t_bench.py').read().split('# every kind makes a mesh')[0])
import json,time,os,sys,subprocess,re
sys.path.insert(0,'/tmp/t'); import fakeapi as F
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
import importlib; X=importlib.import_module('bl_ext.user_default.flow_sim.extend'); X.switch('flow_ai',True)
import importlib
K=importlib.import_module('bl_ext.user_default.flow_sim.extensions.flow_controller'); I=importlib.import_module('bl_ext.user_default.flow_sim.extensions.flow_ai'); T=I.talk; A=bpy.types.WindowManager.flow_api; W=I.tools
os.environ['FLOW_AI_URL']=F.start(); os.environ['no_proxy']='127.0.0.1'; os.environ['NO_PROXY']='127.0.0.1'; bpy.ops.flow_controller.distrust()
def pump(until,most=60):
    t=time.time()
    while time.time()-t<most:
        W.step()
        if until(): return True
        time.sleep(.01)
    return False
idx=json.dumps(A.describe('index'))
def say(t,script,wait=True): F.SCRIPT[:]=script; T.send(t,'k-test','claude-opus-5-6','medium',idx); return not wait or pump(lambda:not T.busy)
# the examples in the guide work
G=I.chat.GUIDE; ex=[]; d=json.JSONDecoder()
for m in re.finditer(r'^\{',G,re.M): ex.append(d.raw_decode(G[m.start():])[0])
print(len(ex)); ck('two examples',len(ex)==2)
for e in ex: A.build(e,clear=True); r=A.simulate(10); print(json.dumps(r)[:1500]); ck('example sound',r['findings']==[],r['findings'])
ck('water moves',r['parts']['High']['full']['last']>1,r['parts'].get('High')); A.build({},clear=True)
ck('system size',True); print('guide',len(G),'index',len(idx),'tools',len(json.dumps(I.chat.SENT)))
led={"breadboard":[{"kind":"UNO","name":"Uno","program":{"language":"arduino","code":"void setup(){pinMode(13,OUTPUT);}\nvoid loop(){digitalWrite(13,HIGH);delay(500);digitalWrite(13,LOW);delay(500);}"}},{"kind":"RESISTOR","name":"R1","settings":{"resistance":220}},{"kind":"LED","name":"L1"}],"connections":[["Uno.13","R1.1"],["R1.2","L1.+"],["L1.-","Uno.GND"]]}
ok=say('make a blinking light',[{'use':[('describe',{'what':'LED, UNO,nope'}),('read',{})]},{'use':[('build',{'spec':led})]},{'text':'I built it. ','use':[('request_run',{'board':'Uno','why':'Blinks the light'})]},{'use':[('simulate',{'seconds':3}),('examine',{'seconds':3})]},{'text':'It blinks, and **0.014 A** flows.'}],False)
ck('card',pump(lambda:any(c['state']=='OPEN' for c in W.cards))); ck('not trusted',not K.maker.allowed(S.objects['Uno'])); ck('waits',T.busy); W.decide(W.cards[0],True); ck('done',pump(lambda:not T.busy,90))
print([(e['kind'],e['text']) for e in T.entries]); ck('said',T.entries[-1]['text'].startswith('It blinks'))
rs=[c for m in F.SEEN[-1]['messages'] if m['role']=='user' for c in m['content'] if c['type']=='tool_result']; print([ (x['content'][:160],x.get('is_error')) for x in rs]); ck('results',len(rs)==6 and not any(x.get('is_error') for x in rs)); sim=json.loads(rs[4]['content']); ck('ran',sim['parts']['L1']['amps']['max']>.005,sim['parts']['L1'])
b=F.SEEN[-1]; print({k:v for k,v in b.items() if k not in('system','tools','messages')},F.HEAD[-1]); ck('prefix',all(F.SEEN[k]['messages']==F.SEEN[k+1]['messages'][:len(F.SEEN[k]['messages'])] and F.SEEN[k]['system']==F.SEEN[k+1]['system'] for k in range(len(F.SEEN)-1)))
def legal(ms):
    for a,b in zip(ms,ms[1:]):
        u=[c['id'] for c in a['content'] if c['type']=='tool_use']
        if u and [c.get('tool_use_id') for c in b['content']]!=u: return False
    return not any(c['type']=='tool_use' for c in ms[-1]['content'])
ck('legal',legal(T.messages))
# faults
ck('bad',say('x',[{'use':[('build','{"spec": {'),('build',{'spec':{'breadboard':[{'kind':'LEDD','name':'q'}]}}),('simulate',{'seconds':-1}),('nope',{}),('change',{'name':'L1','to':{'settings':{'led_color':'BLUE'}}}),('change',{'name':'L1','to':{'bogus':1}})]},{'text':'ok'}])); rs=T.messages[-2]['content']; print([(c['content'][:140],c.get('is_error')) for c in rs]); ck('errors',[bool(c.get('is_error')) for c in rs]==[1,1,1,1,0,1]); ck('changed',S.objects['L1'].flow_part.led_color=='BLUE')
n=len(T.messages); say('y',[{'why':'refusal','text':'no'}]); ck('refusal',len(T.messages)==n and T.entries[-1]['reason']=='REFUSED' and not T.again)
say('z',[{'code':529},{'code':529},{'code':529}]); ck('busy',T.again and T.entries[-1]['reason']=='BUSY',T.entries[-1]); F.SCRIPT[:]=[{'text':'back'}]; T.go('k','claude-haiku-5-5','low'); pump(lambda:not T.busy); ck('again',T.entries[-1]['text']=='back' and 'fallbacks' not in F.SEEN[-1])
say('z',[{'code':401,'type':'authentication_error'}]); ck('key',T.entries[-1]['reason']=='KEY'); print(T.entries[-1])
say('cut',[{'text':'half an answer that stops','cut':1}]); print(T.entries[-1]); ck('cut',T.again and not any(e['text'].startswith('half') for e in T.entries)); ck('legal2',legal(T.messages))
say('slow',[{'text':'word '*200,'slow':.05}],False); time.sleep(.6); T.stop(); ck('stopped',not T.busy and legal(T.messages)); time.sleep(.3); e=len(T.entries); time.sleep(.5); ck('silent after stop',len(T.entries)==e)
A.change('Uno',program={'language':'micropython','code':'print(1)'})
say('tool stop',[{'use':[('read',{}),('request_run',{'board':'Uno','why':'x'}),('read',{})]}],False); pump(lambda:W.cards[-1]['state']=='OPEN' and W.cards[-1]['language']=='micropython'); T.stop(); ck('stop in tool',legal(T.messages) and W.cards[-1]['state']=='OLD',T.messages[-1]); ck('still legal',say('next',[{'text':'fine'}]) and legal(T.messages)); print(T.messages[-2])
say('loop',[{'use':[('read',{})]}]*45); ck('rounds',T.again and len(F.SCRIPT)==5,len(F.SCRIPT)); F.SCRIPT[:]=[]
T.reset()
# outside
p=I.prefs(); p.outside=True; print(I.command(),os.stat(I.folder()+'/door.json').st_mode&0o777); ck('mode',os.stat(I.folder()+'/door.json').st_mode&0o777==0o600 or os.name=='nt')
I.PATIENCE=1; q=subprocess.Popen(I.command(),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True); got={}
import threading
def rd():
    for l in q.stdout: r=json.loads(l); got[r['id']]=r
threading.Thread(target=rd,daemon=True).start(); num=[0]
def rpc(m,p=None,meta=True,wait=True):
    num[0]+=1; k=num[0]; P=dict(p or {})
    if meta: P['_meta']={'io.modelcontextprotocol/protocolVersion':meta if isinstance(meta,str) else '2026-07-28','io.modelcontextprotocol/clientCapabilities':{}}
    q.stdin.write(json.dumps({'jsonrpc':'2.0','id':k,'method':m,'params':P})+'\n'); q.stdin.flush(); ck('answer '+m,pump(lambda:k in got,30)); return got.get(k)
print(json.dumps(rpc('server/discover'))[:300]); print(rpc('tools/list',meta='1999-01-01')); r=rpc('tools/list'); ck('tools',len(r['result']['tools'])==len(I.chat.TOOLS) and r['result']['resultType']=='complete' and 'ttlMs' in r['result'])
r=rpc('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'t','version':'1'}},False); ck('old',r['result']['protocolVersion']=='2025-06-18' and 'resultType' not in r['result']); ck('unknown',rpc('foo',meta=False)['error']['code']==-32601)
r=rpc('tools/call',{'name':'describe','arguments':{'what':'index'}},False); ck('describe',not r['result']['isError'] and 'BATTERY' in r['result']['content'][0]['text'])
r=rpc('tools/call',{'name':'build','arguments':{'spec':{'parts':[{'type':'BATTERY','name':'Bat'}]}}}); print(r); ck('built','Bat' in S.objects)
r=rpc('tools/call',{'name':'request_run','arguments':{'board':'Uno','why':'prints 1'}}); print(r['result']['content']); ck('undecided','not decided' in r['result']['content'][0]['text'] and not K.maker.allowed(S.objects['Uno'])); W.decide(W.cards[-1],False); r=rpc('tools/call',{'name':'request_run','arguments':{'board':'Uno','why':'prints 1'}}); ck('refused','refused' in r['result']['content'][0]['text'] and r['result']['isError']); print([(e['kind'],e['text']) for e in T.entries])
import socket
door=json.load(open(I.folder()+'/door.json')); c=socket.create_connection(('127.0.0.1',door['port'])); c.sendall(b'{"word":"wrong","tool":"read"}\n'); ck('no word, no answer',c.recv(100)==b'')
p.outside=False; r=rpc('tools/call',{'name':'read','arguments':{}}); ck('closed',r['result']['isError'] and "can't be reached" in r['result']['content'][0]['text']); q.stdin.close(); ck('ends',q.wait(5)==0)
# a program changed behind the card
A.change('Uno',program={'language':'micropython','code':'print(2)'}); j=W.submit(W.Job('request_run',{'board':'Uno','why':'x'})); W.step(); A.change('Uno',program={'language':'micropython','code':'print(3)'}); W.decide(W.cards[-1],True); W.step(); ck('swap',j.bad and not K.maker.allowed(S.objects['Uno']),j.text)
bpy.ops.flow_ai.setup(app='JSON'); bpy.ops.flow_ai.setup(app='CODE')
X.switch('flow_ai',False); X.switch('flow_ai',True)
print('BAD',bad)
