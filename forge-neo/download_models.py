"""Concurrent, resumable startup transfers. A failed model never kills the other jobs."""
import concurrent.futures as futures
import fcntl
import hashlib
import http.client
import json
import os
import re
import shutil
import struct
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(os.getenv('NEO_PERSIST_ROOT','/workspace/neo-data'))
LOG = Path(os.getenv('WORKSPACE','/workspace'))/'logs'
SPECS = json.loads(Path(__file__).with_name('models.json').read_text())
CIV = 'https://civitai.com/api/v1/'
LOCK = threading.Lock()


class Problem(Exception):
    """Safe to show in logs."""


def read(path):
    try:
        return json.loads(path.read_text())
    except (ValueError,OSError):
        return None


def write(path,obj):
    temp=path.with_name(path.name+'.tmp')
    temp.write_text(json.dumps(obj,indent=2))
    temp.replace(path)


def request(url,offset=0):
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.hostname not in ('civitai.com','huggingface.co'):
        raise Problem('Unexpected model provider URL')
    token=(os.getenv('CIVITAI_API_KEY') or os.getenv('CIVITAI_TOKEN')) if parsed.hostname=='civitai.com' else os.getenv('HF_TOKEN')
    req=Request(url,headers={'User-Agent':'NeoModelInstaller/3.0','Accept-Encoding':'identity'})
    if token and token.strip():
        req.add_unredirected_header('Authorization','Bearer '+token.strip())
    if offset:
        req.add_header('Range',f'bytes={offset}-')
    try:
        return urlopen(req,timeout=45)
    except HTTPError as e:
        e.close()
        if e.code in (401,403):
            key='CIVITAI_API_KEY' if parsed.hostname=='civitai.com' else 'HF_TOKEN'
            raise Problem(f'HTTP {e.code}. Check {key} and account access.') from None
        if e.code==451:
            raise Problem('HTTP 451. Provider unavailable for legal reasons on this host.') from None
        if e.code==404:
            raise Problem('HTTP 404. Model version or file unavailable.') from None
        raise


def select(s,d,pin):
    if str(d.get('id'))!=str(s['model_id']) or str(d.get('type')).lower()!=s['kind'].lower():
        raise Problem('Unexpected Civitai model identity or type')
    for v in d.get('modelVersions',[]):
        if pin and str(v['id'])!=pin:
            continue
        if 'anima' not in str(v.get('baseModel')).lower() and not pin:
            continue
        for f in sorted(v.get('files',[]),key=lambda f:not f.get('primary')):
            name=f.get('name','')
            if f.get('type')!='Model' or not name.lower().endswith('.safetensors'):
                continue
            url=f.get('downloadUrl') or f"https://civitai.com/api/download/models/{v['id']}"
            url=re.sub('^https://(?:www[.])?civitai[.](?:red|com)/','https://civitai.com/',url)
            return dict(name=name,url=url,sha=(f.get('hashes') or {}).get('SHA256'),
                        version_id=v['id'],baseModel=v.get('baseModel'),trainedWords=v.get('trainedWords',[]))
    raise Problem('No matching Anima safetensors file. Check the version and account access.')


def resolve(s):
    if 'model_id' not in s:
        return s
    pin=str(s.get('version_id') or os.getenv(s.get('version_env','')) or '').strip()
    if pin and not pin.isdecimal():
        raise Problem('Expected a numeric Civitai version ID')
    cache=ROOT/'metadata'/f"{s['model_id']}-{pin or 'selected'}.json"
    data=read(cache)
    if not isinstance(data,dict) or not all(data.get(x) for x in ('name','url','version_id')) or (pin and str(data['version_id'])!=pin):
        with request(CIV+'models/'+str(s['model_id'])) as r:
            data=select(s,json.load(r),pin)
        write(cache,data)
    if not data['name'].endswith('.safetensors') or Path(data['name']).name!=data['name']:
        raise Problem('Unexpected filename in metadata')
    return data


def valid(path,m):
    if not path.is_file():
        return False
    try:
        with path.open('rb') as f:
            if m.get('format')!='pth':
                n=struct.unpack('<Q',f.read(8))[0]
                if not 2<n<100_000_000:
                    return False
                h=json.loads(f.read(n))
                length=path.stat().st_size-n-8
                ends=sorted(v['data_offsets'] for k,v in h.items() if k!='__metadata__')
                pos=0
                for a,b in ends:
                    if a!=pos or b<a:
                        return False
                    pos=b
                if not pos or pos!=length:
                    return False
            elif not m.get('sha'):
                return False
            if m.get('sha'):
                f.seek(0)
                return hashlib.file_digest(f,'sha256').hexdigest()==m['sha'].lower()
            return True
    except (OSError,ValueError,AttributeError,KeyError,TypeError,struct.error):
        return False


def signature(path,m):
    st=path.stat()
    return [st.st_size,st.st_mtime_ns,st.st_ctime_ns,m.get('sha'),m.get('version_id')]


def transfer(path,m,report):
    part=path.with_suffix('.part')
    offset=part.stat().st_size if part.exists() else 0
    try:
        r=request(m['url'],offset)
    except HTTPError as e:
        if e.code!=416 or not offset:
            raise
        if valid(part,m):
            part.replace(path)
            return
        part.unlink()
        raise
    with r:
        if r.status==200:
            offset=0
        elif r.status!=206 or not r.headers.get('Content-Range','').startswith(f'bytes {offset}-'):
            part.unlink(missing_ok=True)
            raise OSError('Range response mismatch')
        if 'html' in r.headers.get('Content-Type','') or 'json' in r.headers.get('Content-Type',''):
            raise Problem('Provider returned a web page. Check access.')
        size=int(r.headers.get('Content-Length') or 0)
        total=offset+size if size else 0
        if size and shutil.disk_usage(path.parent).free < size+512*1024**2:
            raise Problem('Insufficient disk space. Free space and retry.')
        report(status='downloading',size_bytes=total,downloaded_bytes=offset)
        last=time.monotonic()
        with part.open('ab' if offset else 'wb') as out:
            while chunk:=r.read(2**20):
                out.write(chunk)
                if time.monotonic()-last>=1:
                    report(downloaded_bytes=out.tell())
                    last=time.monotonic()
        if total and part.stat().st_size!=total:
            raise OSError('Incomplete download')
    report(status='checking',downloaded_bytes=part.stat().st_size)
    if not valid(part,m):
        part.unlink(missing_ok=True)
        raise OSError('Integrity check failed')
    part.replace(path)


def install(s,report):
    for attempt in range(4):
        try:
            report(status='resolving')
            m=resolve(s)
            path=ROOT/'models'/s['folder']/m['name']
            path.parent.mkdir(parents=True,exist_ok=True)
            stamp=ROOT/'metadata'/(hashlib.sha256(str(path).encode()).hexdigest()+'.ok')
            report(name=path.name,status='checking')
            if path.is_file() and ((os.getenv('NEO_RECHECK')!='1' and read(stamp)==signature(path,m)) or valid(path,m)):
                state='present'
            else:
                transfer(path,m,report)
                state='downloaded'
            write(stamp,signature(path,m))
            report(status=state,size_bytes=path.stat().st_size)
            print(s['name'],state,flush=True)
            return True
        except Problem as e:
            error=str(e)
            break
        except Exception as e:
            error=f'HTTP {e.code}' if isinstance(e,HTTPError) else type(e).__name__
            if isinstance(e,OSError) and e.errno==28:
                error='Disk full'
                break
            if str(e)=='Integrity check failed':
                error=str(e)
            if attempt<3:
                report(status='retrying')
                time.sleep(2**(attempt+1))
    report(status='error',error=error)
    print(s['name'],error,flush=True)
    return False


def main():
    (ROOT/'metadata').mkdir(parents=True,exist_ok=True)
    LOG.mkdir(parents=True,exist_ok=True)
    with (ROOT/'.download.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        pid=LOG/'neo-model-download.pid'
        pid.write_text(str(os.getpid()))
        rows=[dict(name=s['name'],folder=s['folder'],repo='Civitai' if 'model_id' in s else 'Hugging Face',status='queued') for s in SPECS]
        def update(i,**kw):
            with LOCK:
                rows[i].update(kw)
                write(LOG/'neo-model-status.json',{'models':rows})
        def work(i):
            return install(SPECS[i],lambda **kw:update(i,**kw))
        # Keep two workers available for the encoder, VAE and upscalers while the
        # first checkpoint is downloading. Never start all nine files at once.
        try:
            update(0)
            with futures.ThreadPoolExecutor(max_workers=3) as pool:
                results=list(pool.map(work,[0,2,3,7,8,4,1,5,6]))
            return int(not all(results))
        finally:
            pid.unlink(missing_ok=True)


if __name__=='__main__':
    raise SystemExit(main())
