"""Fetch the locked v3.2 runtime in restartable chunks. Only the shipped digests are trusted."""
import concurrent.futures as futures
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE=Path(__file__).resolve().parent
REPO='ftbpro04/vast-forge-neo'
TOKEN_URL='https://ghcr.io/token?service=ghcr.io&scope=repository:'+REPO+':pull'
BLOBS='https://ghcr.io/v2/'+REPO+'/blobs/sha256:'
RANGE_BYTES=16*1024**2
IO_TIMEOUT=30
CACHE=Path('/opt/neo-parts')
MARK=Path('/opt/neo-runtime-ready')
LOG=Path(os.environ.get('WORKSPACE','/workspace'))/'logs'
STATUS=LOG/'runtime.txt'
guard=threading.Lock()
progress={}
last=0
total=0


class Issue(Exception):
    pass


def note(text, console=True):
    if console:
        print(text,flush=True)
    tmp=STATUS.with_suffix('.partial')
    tmp.write_text(text)
    tmp.replace(STATUS)


def show(i,done,force=False):
    global last
    with guard:
        progress[i]=done
        if force or time.monotonic()-last>1:
            n=sum(progress.values())
            note(f'Forge and CUDA download · {100*n/total:.0f}% · {n/1e9:.2f} of {total/1e9:.2f} GB',force)
            last=time.monotonic()


def get(url,token=None,offset=0,end=None):
    req=Request(url,headers={'User-Agent':'ForgeNeo-Vast/3.2.1','Accept-Encoding':'identity'})
    if token:
        # Signed object URLs must never receive the registry credential.
        req.add_unredirected_header('Authorization','Bearer '+token)
    if end is not None:
        req.add_header('Range',f'bytes={offset}-{end}')
    return urlopen(req,timeout=IO_TIMEOUT)


def correct(path,size,sha):
    if not path.is_file() or path.stat().st_size!=size:
        return False
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()==sha


def transfer(i,size,sha,token=None):
    target=CACHE/f'part-{i:04d}'
    partial=target.with_suffix('.partial')
    if correct(target,size,sha):
        show(i,size,True)
        return target
    if correct(partial,size,sha):
        partial.replace(target)
        show(i,size,True)
        return target
    if partial.exists() and partial.stat().st_size>=size:
        partial.unlink()
    offset=partial.stat().st_size if partial.exists() else 0
    if not token:
        with get(TOKEN_URL) as r:
            token=json.load(r)['token']
    # Keep individual requests small even on a first download. The full blob
    # digest is still mandatory before reusing a file or extracting anything.
    while offset<size:
        end=min(offset+RANGE_BYTES,size)-1
        try:
            response=get(BLOBS+sha,token,offset,end)
        except HTTPError as e:
            if e.code!=416:
                raise
            e.close()
            if offset:
                partial.unlink(missing_ok=True)
                raise
            # Some proxies reject even a valid initial range. Try one plain GET.
            response=get(BLOBS+sha,token)
        with response as r:
            if r.status==200:
                # Range ignored. Consume the response once, replacing any prefix.
                offset,end=0,size-1
            elif r.status!=206 or r.headers.get('Content-Range')!=f'bytes {offset}-{end}/{size}':
                partial.unlink(missing_ok=True)
                raise Issue('Unexpected byte range from registry')
            with partial.open('ab' if offset else 'wb') as out:
                while data:=r.read(1024*1024):
                    if out.tell()+len(data)>end+1:
                        raise Issue('Unexpected registry file length')
                    out.write(data)
                    show(i,out.tell())
                offset=out.tell()
                if offset!=end+1:
                    raise Issue('Incomplete transfer')
    if not correct(partial,size,sha):
        if partial.stat().st_size>=size:
            partial.unlink()
        raise Issue('Incomplete transfer or digest mismatch')
    partial.replace(target)
    show(i,size,True)
    return target


def download(pair):
    i,(size,sha)=pair
    for attempt in range(5):
        try:
            return transfer(i,size,sha)
        except Exception as e:
            if isinstance(e,HTTPError):
                message='GHCR HTTP '+str(e.code)
                e.close()
            elif isinstance(e,Issue):
                message=str(e)
            elif isinstance(e,OSError) and e.errno==28:
                raise Issue('Container disk full. Free space before retrying.') from None
            else:
                message=type(e).__name__
            print(f'Runtime part {i+1}, attempt {attempt+1}: {message}',flush=True)
            if attempt<4:
                time.sleep(2**attempt)
    raise Issue(f'Part {i+1} failed ({message}). Use Retry downloads to resume.')


def extract(files):
    # Only extract after every part passed the built-in size and SHA-256 checks.
    note('Unpacking verified Forge and CUDA files')
    with subprocess.Popen(['cat',*map(str,files)],stdout=subprocess.PIPE) as source:
        try:
            subprocess.run(['tar','--zstd','-xf','-','--no-same-owner','--no-overwrite-dir','-C','/'],stdin=source.stdout,check=True)
        finally:
            source.stdout.close()
        if source.wait():
            raise Issue('Unable to read all verified parts')
    for f in ('/opt/forge-neo/launch.py','/opt/venv/bin/python','/opt/constraints.txt'):
        if not Path(f).is_file():
            raise Issue('Missing file after setup: '+f)


def install():
    global total
    lock=(HERE/'runtime.json').read_bytes()
    build=hashlib.sha256(lock).hexdigest()
    if MARK.exists() and MARK.read_text()==build and Path('/opt/venv/bin/python').is_file():
        note('Forge runtime ready · cached')
        return
    CACHE.mkdir(parents=True,exist_ok=True)
    parts=json.loads(lock)['parts']
    total=sum(n for n,_ in parts)
    if not total or not all(len(s)==64 and all(c in '0123456789abcdef' for c in s) and n>0 for n,s in parts):
        raise Issue('Invalid runtime inventory')
    if shutil.disk_usage(CACHE).free < 16*1024**3:
        raise Issue('Less than 16 GiB free on container disk. Free space before retrying.')
    note(f'Connecting to the runtime registry · {len(parts)} resumable parts')
    with futures.ThreadPoolExecutor(max_workers=4) as pool:
        files=list(pool.map(download,enumerate(parts)))
    extract(files)
    note('Checking Torch, CUDA libraries and extension dependencies')
    subprocess.run(['/opt/venv/bin/python','-c',
        'import torch, torchvision, cv2, gradio, mediapipe, ultralytics, dynamicprompts; '
        'assert torch.version.cuda.startswith("13."); assert torch.backends.cudnn.version(); '
        'print("Runtime imports OK", torch.__version__, torch.version.cuda)'],check=True,timeout=120)
    MARK.write_text(build)
    for f in files:
        f.unlink(missing_ok=True)
    note('Forge runtime installed')


if __name__=='__main__':
    try:
        install()
    except Exception as e:
        note('Setup paused · '+(str(e) if isinstance(e,Issue) else type(e).__name__+' · see Runtime log and retry'))
        sys.exit(1)
