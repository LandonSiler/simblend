import sys,os,subprocess,shutil,json,zipfile,importlib.util,tempfile,http.server,threading
S=sys.argv[1]        # folder of the add-on; plain Python with git, not in run_tests.py
sp=importlib.util.spec_from_file_location('g',S+'/github.py'); G=importlib.util.module_from_spec(sp); sp.loader.exec_module(G); bad=0
def ck(n,ok,*x):
    global bad; bad+=not ok; print('ok ' if ok else 'FAIL',n,*([] if ok else x))
T=tempfile.mkdtemp(); R=T+'/r'; sh=lambda *a:subprocess.run(['git','-c','user.name=t','-c','user.email=t@t','-c','core.autocrlf=true',*a],cwd=R,check=True,capture_output=True)
shutil.copytree(S,R+'/addon',ignore=shutil.ignore_patterns('__pycache__')); os.remove(R+'/addon/GONE') if os.path.exists(R+'/addon/GONE') else 0
sh('init','-b','main'); open(R+'/.gitattributes','w').write('* -text\n'); sh('add','-A'); sh('commit','-m','old'); sh('config','uploadpack.allowAnySHA1InWant','true')
# git: the address goes to the folder by a rewrite in a private config
os.environ.update(HOME=T); open(T+'/.gitconfig','w').write(f'[url "file://{R}"]\n\tinsteadOf = https://github.com/a/b.git\n[safe]\n\tdirectory=*\n')
mine=(0,21,0); goal=T+'/goal'
def why(f):
    try: return str(f())
    except G.GitHubError as e: return f'!{e}|{e.access}'
k=G.newest('a/b',mine,goal); ck('no file yet',k['path'] is None and len(k['commit'])==40,k)
json.dump(G.describe(R+'/addon','0.39.0','addon'),open(R+'/RELEASE.json','w')); sh('add','-A'); sh('commit','-m','r')
k2=G.newest('https://github.com/a/b.git',mine,goal,known=k); ck('found',k2['path'].endswith('simblend-0.39.0.zip'),k2)
z=zipfile.ZipFile(k2['path']); ck('whole',{n:z.read(n) for n in z.namelist()}=={os.path.relpath(os.path.join(r,f),S).replace(os.sep,'/'):open(os.path.join(r,f),'rb').read() for r,d,fs in os.walk(S) if '__pycache__' not in r for f in fs})
ck('same again',G.newest('a/b',mine,goal,known=k2) is not k2 and G.newest('a/b',mine,goal,known=k2)==k2); ck('not newer',G.newest('a/b',(0,22,0),goal)['path'] is None and os.listdir(goal)==[])
open(R+'/addon/nodes.py','a').write('#x'); sh('commit','-am','partial'); w=why(lambda:G.newest('a/b',mine,goal)); ck('altered','not complete' in w and os.listdir(goal)==[],w)
sh('rm','--cached','addon/nodes.py'); sh('commit','-m','m'); ck('missing','not complete' in why(lambda:G.newest('a/b',mine,goal)))
open(R+'/RELEASE.json','w').write('{"version":"0.39.0","path":"../x","files":{"a":"b"}}'); sh('add','-A'); sh('commit','-m','z'); ck('bad paths',"can't be read" in why(lambda:G.newest('a/b',mine,goal)))
ck('repo names',all(why(lambda:G.newest(x,mine,goal)).startswith('!The repository') for x in ('x','--upload-pack=x/y','a/..','http://e.com/a/b','a/b c')))
# the web, with a server that plays GitHub
sh('checkout','HEAD~3','--','.') ; log=[]
arch=lambda: subprocess.run(['git','archive','--format=zip','--prefix=a-b-123/','HEAD~3'],cwd=R,capture_output=True).stdout
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        log.append((self.path,self.headers.get('Authorization'),self.headers.get('User-Agent'))); a=self.headers.get('Authorization'); p=self.path
        if p.startswith('/repos') and a!='Bearer tok' and not H.public: self.send_response(404); self.end_headers(); return
        if '/commits/' in p: b=b'c'*40
        elif 'RELEASE' in p: b=open(R+'/RELEASE.json','rb').read()
        elif 'zipball' in p: self.send_response(302); self.send_header('Location',f'https://other.test/dl'); self.end_headers(); return
        else: b=arch()
        self.send_response(200); self.end_headers(); self.wfile.write(b)
H.public=False; srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
import urllib.request,http.client
class C(http.client.HTTPConnection):
    def __init__(s,host,**k): k.pop('context',None); super().__init__('127.0.0.1',srv.server_port,timeout=9)
class HH(urllib.request.HTTPSHandler):
    def https_open(s,req): return s.do_open(C,req)
real=urllib.request.HTTPSHandler; urllib.request.HTTPSHandler=HH; os.environ['no_proxy']='*'
for v in [v for v in os.environ if v.lower().endswith('_proxy') and v.lower()!='no_proxy']: del os.environ[v]
G.git=lambda:None
w=why(lambda:G.newest('a/b',mine,goal)); ck('private',w.endswith('|True') and 'private' in w,w)
k=G.newest('a/b',mine,goal,token='tok'); ck('by token',k['path'] and zipfile.ZipFile(k['path']).testzip() is None,k); print(log)
ck('token stays',[l[1] for l in log if l[0]=='/dl']==[None] and all(l[2]=='SimBlend' for l in log))
ck('wrong token','token' in why(lambda:G.newest('a/b',mine,goal,token='bad'))); H.public=True; ck('public',G.newest('a/b',mine,goal)['path'])
srv.shutdown(); ck('no net',"can't be reached" in (srv.server_close() or why(lambda:G.newest('a/b',mine,goal))))
shutil.rmtree(T); print('BAD',bad)
