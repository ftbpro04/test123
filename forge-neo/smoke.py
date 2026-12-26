"""CI starts the same subprocesses as production with CPU and no user weights."""
import os
import time
import subprocess
import sys
from pathlib import Path
import requests
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
base='https://127.0.0.1:18080'
run=Path('/tmp/neo-v3')
log=Path('/workspace/logs')
assert Path('/workspace').stat().st_dev != Path('/opt/forge-neo').stat().st_dev
print('Testing separate workspace filesystem', flush=True)
proc=subprocess.Popen([sys.executable,'-u','/opt/template/start.py'],env=dict(os.environ,NEO_CPU_SMOKE='1'))
client=requests.Session()
client.verify=False
try:
    for i in range(160):
        time.sleep(2)
        assert proc.poll() is None,'Supervisor exited'
        if not (run/'link').exists():
            continue
        try:
            if not client.cookies:
                for path in ['/','/jupyter/api/status','/_neo/api/status']:
                    assert client.get(base+path,timeout=4).status_code==403
                assert client.get((run/'link').read_text(),timeout=5).status_code==200
            s=client.get(base+'/_neo/api/status',timeout=6).json()
            if i%10==0:
                print(s['startup'],s['services'],flush=True)
            if s['services']['jupyter'] and s['services']['comfy']:
                j=client.get(base+'/jupyter/api/status',timeout=10)
                f=client.get(base+'/',timeout=15)
                if f.status_code==200 and j.status_code==200 and 'kernels' in j.json() and 'gradio' in f.text.lower():
                    time.sleep(6)
                    assert client.get(base+'/config',timeout=15).json()['components']
                    assert 'recovery mode' not in s['startup']
                    output=(log/'neo-container.log').read_text(errors='replace')
                    assert 'Failed reading extension data' not in output
                    assert 'Error calling: /opt/forge-neo/extensions/' not in output
                    assert '*** Error loading script:' not in output
                    assert 'ad_checkpoint' in client.get(base+'/config',timeout=12).text
                    for name in ('POSES','INTERCHANGE','EXTRA'):
                        assert Path('/opt/forge-neo/extensions/sd-dynamic-prompts/wildcards',name+'.txt').read_bytes()==b''
                    for rel in ('models','outputs','output','extensions/sd-dynamic-prompts/wildcards'):
                        path=Path('/opt/forge-neo')/rel
                        assert path.is_symlink() and path.resolve().is_relative_to('/workspace/neo-data'), path
                    print('Separate storage links and blank wildcards passed')
                    print('HTTPS access control, Forge UI and Jupyter API passed')
                    break
                print(f.status_code,j.status_code,flush=True)
        except (requests.RequestException,ValueError):
            continue
        if (log/'neo-container.log').exists() and (log/'neo-container.log').read_text().count('forge starting')>=2:
            raise RuntimeError('Forge failed its first launch')
    else:
        raise RuntimeError('Startup timeout')
finally:
    proc.terminate()
    proc.wait(timeout=45)
    for filename in ['neo-container.log','neo-dashboard.log','jupyter.log','gateway.log']:
        p=log/filename
        if p.exists():
            print(filename)
            print('\n'.join(line for line in p.read_text(errors='replace').splitlines() if 'token' not in line.lower() and '/open/' not in line)[-19000:])
