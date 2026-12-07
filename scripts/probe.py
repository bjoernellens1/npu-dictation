#!/usr/bin/env python3
"""Local API smoke test; timings are not device-placement evidence."""
import argparse, json, time, urllib.request, urllib.parse, pathlib, uuid, hashlib

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base',required=True); p.add_argument('--chat-model'); p.add_argument('--stt-model'); p.add_argument('--audio',type=pathlib.Path); p.add_argument('--out',type=pathlib.Path,required=True)
    a=p.parse_args(); u=urllib.parse.urlsplit(a.base)
    if u.scheme!='http' or u.hostname not in ('localhost','127.0.0.1','::1') or u.username or u.password: p.error('Use a local HTTP endpoint')
    if bool(a.audio)!=bool(a.stt_model) or not (a.chat_model or a.audio): p.error('Supply chat model and/or audio plus STT model')
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs): return None
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    results=[]
    def request(name,path,body,content_type,model):
        start=time.monotonic(); row={'test':name,'model':model,'status':'failed','device':'unverified'}
        try:
            with opener.open(urllib.request.Request(a.base.rstrip('/')+path,data=body,headers={'Content-Type':content_type}),timeout=120) as r:
                payload=json.load(r)
            value=payload['choices'][0]['message']['content'] if name=='chat' else payload['text']
            if not isinstance(value,str) or not value.strip(): raise ValueError('empty response')
            row.update(status='pass',output_characters=len(value))
        except Exception as e: row['error_type']=type(e).__name__
        row['seconds']=round(time.monotonic()-start,4); results.append(row)
    if a.chat_model:
        body=json.dumps({'model':a.chat_model,'messages':[{'role':'user','content':'Correct punctuation only: hello world'}],'stream':False}).encode()
        request('chat','/chat/completions',body,'application/json',a.chat_model)
    if a.audio:
        data=a.audio.read_bytes(); b=uuid.uuid4().hex; body=(f'--{b}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{a.stt_model}\r\n--{b}\r\nContent-Disposition: form-data; name="file"; filename="sample.wav"\r\nContent-Type: audio/wav\r\n\r\n').encode()+data+f'\r\n--{b}--\r\n'.encode()
        request('stt','/audio/transcriptions',body,f'multipart/form-data; boundary={b}',a.stt_model); results[-1]['fixture_sha256']=hashlib.sha256(data).hexdigest()
    a.out.parent.mkdir(parents=True,exist_ok=True); a.out.write_text(json.dumps(results,indent=2)+'\n'); return int(any(r['status']!='pass' for r in results))
if __name__=='__main__': raise SystemExit(main())
