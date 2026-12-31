#!/usr/bin/env bash
# Run on a Linux amd64 Docker host. This test supplies no cloud or model keys.
set +x
set -euo pipefail
: "${IMAGE:?Set IMAGE to the built Docker image}"
python3 -u - "$IMAGE" <<'PY'
import http.client as http
import json, re, secrets, ssl, subprocess, sys, time
from urllib.parse import urlsplit

name = 'neo-test-' + secrets.token_hex(6)
volume = name + '-data'
origin = 'https://127.0.0.1:18080'
clock = time.monotonic

def docker(*args, check=True, stdin=None, timeout=65):
    p = subprocess.run(['docker', *args], text=True, input=stdin, capture_output=True,
                       errors='replace', timeout=timeout)
    if check and p.returncode:
        raise RuntimeError('docker ' + args[0] + ' failed: ' + redact(p.stderr[-1400:]))
    return p.stdout if check else p.stdout + p.stderr

def redact(s):
    lines = []
    for line in s.splitlines():
        if re.search(r'(?i)token|passw|secret|cookie|authorization|/open/|\bkey\b|api.key|private dashboard',line):
            continue
        line = re.sub(r'(?i)https?://\S+|[a-zA-Z0-9_=+-]{32,}', '[redacted]',line)
        lines.append('  ' + line[:360])
    return '\n'.join(lines)

def get(path, cookie=''):
    # Loopback only. The container generates its own certificate on every boot.
    c = http.HTTPSConnection('127.0.0.1',18080,context=ssl._create_unverified_context(),timeout=10)
    try:
        c.request('GET',path,headers={'Cookie':cookie} if cookie else {})
        r = c.getresponse()
        return r.status, r.read(), r.getheader('Set-Cookie','').split(';')[0]
    finally:
        c.close()

def check_files(boot):
    docker('exec','-i',name,'python3', '-',str(boot),stdin=r"""
from pathlib import Path
import sys, json, subprocess
app=Path('/opt/forge-neo')
specs=json.loads(Path('/opt/template/extensions.json').read_text())
assert len(specs)==5
for item in specs:
    folder=app/'extensions'/item['name']
    assert folder.is_dir() and any(folder.iterdir()), folder
    if (folder/'.git').exists():
        assert subprocess.check_output(['git','-C',str(folder),'rev-parse','HEAD'],text=True).strip()==item['ref'],folder
assert Path('/workspace').stat().st_dev != app.stat().st_dev
w=app/'extensions/sd-dynamic-prompts/wildcards'
assert w.resolve().is_relative_to('/workspace/neo-data')
for f in ('POSES.txt','INTERCHANGE.txt','EXTRA.txt'):
    data=(w/f).read_bytes()
    assert data==(b'edited' if sys.argv[1]=='2' and f=='POSES.txt' else b''),f
if sys.argv[1]=='1':
    (w/'POSES.txt').write_bytes(b'edited')
s=Path('/workspace/logs/neo-container.log').read_text(errors='replace')
for msg in ('Failed reading extension data','Error calling: /opt/forge-neo/extensions/','*** Error loading script:'):
    assert msg not in s,msg
""")

def boot(n, old_cookie=''):
    t0 = clock()
    cookie = ''
    dashboard = jupyter = False
    last = -30
    while clock()-t0 < 780:
        elapsed = int(clock()-t0)
        if elapsed-last >= 25:
            last = elapsed
            if docker('inspect','--format','{{.State.Running}}',name).strip()!='true':
                raise RuntimeError('Container stopped before all services were ready')
            print('Boot', n, 'elapsed', elapsed, 's')
        if elapsed>90 and not dashboard:
            raise RuntimeError('No working private dashboard within 90 s')
        try:
            if not cookie:
                url = docker('exec',name,'cat','/tmp/neo-v3/link',check=False).strip()
                if not url.startswith(origin+'/open/'):
                    time.sleep(1)
                    continue
                for path in ('/','/jupyter/api/status','/_neo/api/status'):
                    assert get(path)[0]==403, 'Unauthenticated access was allowed'
                if old_cookie:
                    assert get('/_neo/api/status',old_cookie)[0]==403, 'Old session survived restart'
                code, _, candidate = get(urlsplit(url).path)
                if code!=302 or not candidate:
                    time.sleep(1)
                    continue
                cookie = candidate
            status, body, _ = get('/_neo/api/status',cookie)
            if status==200:
                payload=json.loads(body)
                services=payload['services']
                if not dashboard and get('/_neo/',cookie)[0]==200:
                    dashboard=True
                    print('Access controls and passwordless dashboard OK at',elapsed,'s')
                if elapsed==last:
                    print('Startup',redact(str(payload.get('startup',''))),redact(str(payload.get('runtime_step',''))))
                if 'Retry downloads' in payload.get('startup',''):
                    raise RuntimeError('Setup paused. See runtime diagnostics below')
                if 'Forge exited' in payload.get('startup',''):
                    raise RuntimeError('First Forge launch failed')
                if not jupyter and services['jupyter']:
                    js,jbody,_=get('/jupyter/api/status',cookie)
                    if js==200 and 'kernels' in json.loads(jbody) and get('/jupyter/lab',cookie)[0]==200:
                        print('JupyterLab UI and API OK at',elapsed,'s')
                        jupyter=True
                if dashboard and jupyter and services['comfy']:
                    code,ui,_=get('/',cookie)
                    cfg,raw,_=get('/config',cookie)
                    if code==cfg==200 and b'gradio' in ui.lower() and json.loads(raw)['components']:
                        assert b'ad_checkpoint' in raw, 'ADetailer UI missing'
                        assert 'recovery mode' not in payload.get('startup','').lower()
                        check_files(n)
                        print('Forge UI, five extensions and wildcard files OK at',elapsed,'s')
                        return cookie
        except (OSError,http.HTTPException,json.JSONDecodeError):
            pass
        time.sleep(2)
    raise RuntimeError('Timed out waiting for full readiness')

created = False
try:
    docker('volume','create',volume)
    created=True
    docker('run','-d','--name',name,'--platform','linux/amd64',
           '-e','NEO_CPU_SMOKE=1','-e','PUBLIC_IPADDR=127.0.0.1','-e','VAST_TCP_PORT_18080=18080',
           '-p','127.0.0.1:18080:18080','--tmpfs','/workspace:rw,size=2g',
           '--mount',f'type=volume,source={volume},target=/workspace/neo-data',sys.argv[1],timeout=300)
    prev=boot(1)
    docker('restart','-t','35',name)
    boot(2,prev)
    print('Cold boot and restart passed. User wildcard edit persisted.')
except Exception as exc:
    print('Release test failed:',redact(str(exc)))
    print(redact(docker('logs','--tail','50',name,check=False)))
    print(redact(docker('exec',name,'sh','-c',
        'df -h /opt /workspace; for f in /workspace/logs/*.log; do echo "$f"; tail -n 45 "$f"; done',
        check=False)))
    sys.exit(1)
finally:
    docker('rm','-f',name,check=False)
    if created:
        docker('volume','rm',volume,check=False)
PY
