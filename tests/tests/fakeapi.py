# a stand-in for the API: plays a script of answers; checks what it gets
import json,http.server,threading,sys,time
SEEN=[]; SCRIPT=[]; HEAD=[]
def ev(k,**d): return f"event: {k}\ndata: {json.dumps({'type':k,**d})}\n\n".encode()
class H(http.server.BaseHTTPRequestHandler):
    def log_message(*a): pass
    def do_POST(self):
        b=json.loads(self.rfile.read(int(self.headers['content-length']))); SEEN.append(b); HEAD.append(dict(self.headers))
        s=SCRIPT.pop(0) if SCRIPT else {'text':'(end of script)'}
        if callable(s): s=s(b)
        if 'code' in s:
            d=json.dumps({'type':'error','error':{'type':s.get('type','x'),'message':s.get('msg','no')}}).encode(); self.send_response(s['code']); self.send_header('content-length',str(len(d))); self.send_header('retry-after','0'); self.end_headers(); self.wfile.write(d); return
        self.send_response(200); self.send_header('content-type','text/event-stream'); self.end_headers(); w=lambda x:(self.wfile.write(x),self.wfile.flush())
        try:
            w(ev('message_start',message={'id':'m','role':'assistant','content':[],'usage':{'input_tokens':10,'cache_read_input_tokens':5,'output_tokens':1}})); i=0
            w(ev('content_block_start',index=i,content_block={'type':'thinking','thinking':'','signature':''})); w(ev('content_block_delta',index=i,delta={'type':'thinking_delta','thinking':s.get('note','Looking at the scene')})); w(ev('content_block_delta',index=i,delta={'type':'signature_delta','signature':'sig'})); w(ev('content_block_stop',index=i)); i+=1; w(ev('ping'))
            if 'text' in s:
                w(ev('content_block_start',index=i,content_block={'type':'text','text':''}))
                t=s['text']; 
                for k in range(0,len(t),12): w(ev('content_block_delta',index=i,delta={'type':'text_delta','text':t[k:k+12]})); time.sleep(s.get('slow',0))
                if s.get('cut'): return
                w(ev('content_block_stop',index=i)); i+=1
            for n,(name,inp) in enumerate(s.get('use',())):
                w(ev('content_block_start',index=i,content_block={'type':'tool_use','id':f'tu_{len(SEEN)}_{n}','name':name,'input':{}})); j=inp if isinstance(inp,str) else json.dumps(inp)
                for k in range(0,len(j),40): w(ev('content_block_delta',index=i,delta={'type':'input_json_delta','partial_json':j[k:k+40]}))
                w(ev('content_block_stop',index=i)); i+=1
            w(ev('message_delta',delta={'stop_reason':s.get('why','tool_use' if s.get('use') else 'end_turn')},usage={'output_tokens':20})); w(ev('message_stop'))
        except (BrokenPipeError,ConnectionError): pass
def start():
    s=http.server.ThreadingHTTPServer(('127.0.0.1',0),H); s.daemon_threads=True; threading.Thread(target=s.serve_forever,daemon=True).start(); return f'http://127.0.0.1:{s.server_port}/v1/messages'
