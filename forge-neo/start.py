"""Supervise the independent services. Only the HTTPS gateway binds externally."""
import ast
import json
import os
import secrets
import shutil
from storage_layout import attach
import signal
import socket
import subprocess as sp
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = Path('/opt/forge-neo')
WORK = Path(os.getenv('WORKSPACE', '/workspace'))
ROOT = Path(os.getenv('NEO_PERSIST_ROOT', WORK/'neo-data'))
LOG = WORK/'logs'
RUN = Path('/tmp/neo-v3')
TEST = os.getenv('NEO_CPU_SMOKE') == '1'
PY = sys.executable
stopping = False
services = {}


def save(path, obj):
    tmp = path.with_suffix('.new')
    tmp.write_text(json.dumps(obj, indent=2))
    tmp.replace(path)


def read(path):
    try:
        obj = json.loads(path.read_text())
        if isinstance(obj, dict):
            return obj
    except (OSError, ValueError):
        pass
    return {}


def note(msg):
    print('Forge:', msg, flush=True)
    (LOG/'startup.txt').write_text(msg)


def gateway(token):
    RUN.mkdir(mode=0o700, exist_ok=True)
    ip = os.getenv('PUBLIC_IPADDR') or os.getenv('VAST_IPADDR') or '127.0.0.1'
    port = os.getenv('VAST_TCP_PORT_18080') or '18080'
    link = secrets.token_hex(32)
    conf = (HERE/'gateway.conf').read_text().replace('@JUPYTER@',token).replace('@LINK@', link).replace(
        '@COOKIE@', secrets.token_hex(32)).replace('@ID@', secrets.token_hex(5))
    (RUN/'nginx.conf').write_text(conf)
    sp.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','90',
            '-subj','/CN=Neo','-addext','subjectAltName=IP:'+ip,
            '-keyout',str(RUN/'key.pem'),'-out',str(RUN/'cert.pem')],
           check=True, stderr=sp.DEVNULL)
    url = f'https://{ip}:{port}/open/{link}'
    (RUN/'link').write_text(url)
    sp.run(['openssl','x509','-in',str(RUN/'cert.pem'),'-noout','-fingerprint','-sha256'],check=True)
    print('Private dashboard (do not share logs):', url if not TEST else '[test]', flush=True)


def storage():
    attach(APP, ROOT, HERE / 'seed')


def configure(rows, clean=False):
    tree = ast.parse((APP/'modules/launch_utils.py').read_text())
    uid = next(ast.literal_eval(n.value) for n in tree.body
               if getattr(getattr(n,'target',None),'id',None)=='VERSION_UID')
    config, ui = ROOT/'config.json', ROOT/'ui-config.json'
    settings = read(config)
    if clean or (config.exists() and settings.get('VERSION_UID') != uid) or (
            ui.exists() and not isinstance(safe_json(ui),dict)):
        bak = ROOT/('settings-backup-'+str(time.time_ns()))
        bak.mkdir()
        for path in (config,ui):
            if path.exists():
                shutil.move(str(path), str(bak/path.name))
        print('Previous settings preserved in',bak,flush=True)
        settings = {}
    settings.update(VERSION_UID=uid)
    settings.setdefault('forge_preset','anima')
    good = [r for r in rows if r.get('status') in ('downloaded','present')]
    ckpt = next((r['name'] for r in good if r.get('folder')=='Stable-diffusion'),None)
    if ckpt and settings.get('sd_model_checkpoint') in (None,'','None'):
        settings['sd_model_checkpoint'] = ckpt
    modules = [str(APP/'models'/r['folder']/r['name']) for r in good if r.get('folder') in ('text_encoder','VAE')]
    current = settings.get('forge_additional_modules') or []
    if not current or all(Path(p).name in ('qwen_3_06b_base.safetensors','qwen_image_vae.safetensors') for p in current if isinstance(p,str)):
        settings['forge_additional_modules'] = modules
        settings['forge_additional_modules_anima'] = modules
    save(config,settings)


def safe_json(path):
    try:
        return json.loads(path.read_text())
    except (ValueError,OSError):
        return None


def launch(name, cmd, log, cwd=HERE):
    path = LOG/log
    if path.exists() and path.stat().st_size > 16*1024*1024:
        path.replace(path.with_suffix('.previous'))
    env = os.environ.copy()
    for key in ('COMMANDLINE_ARGS','GRADIO_AUTH','GRADIO_SERVER_NAME','GRADIO_SHARE','DASHBOARD_PASSWORD','CONTAINER_API_KEY'):
        env.pop(key,None)
    if name not in ('models','dashboard'):
        for key in ('CIVITAI_TOKEN','CIVITAI_API_KEY','HF_TOKEN','CONTAINER_API_KEY','DASHBOARD_PASSWORD'):
            env.pop(key,None)
    if name in ('forge','lab'):
        env['PATH']='/opt/venv/bin:'+env['PATH']
    if name=='forge':
        env['VIRTUAL_ENV']='/opt/venv'
    with path.open('a') as out:
        print(time.ctime(),name,'starting',file=out,flush=True)
        proc = sp.Popen(cmd,cwd=cwd,env=env,stdin=sp.DEVNULL,stdout=out,stderr=sp.STDOUT)
    services[name] = proc
    return proc


def online(port):
    try:
        with socket.create_connection(('127.0.0.1',port),timeout=0.3):
            return True
    except OSError:
        return False


def stop(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except sp.TimeoutExpired:
            proc.kill()
            proc.wait()


def halt(*args):
    global stopping
    stopping = True


def core_ready(rows):
    ready = {r['folder'] for r in rows if r.get('status') in ('present','downloaded')}
    return ready >= {'Stable-diffusion','VAE','text_encoder'}


def main():
    print('Anima v3.2.1 · starting dashboard and JupyterLab',flush=True)
    os.umask(0o077)
    for d in (ROOT,LOG):
        d.mkdir(parents=True, exist_ok=True)
    for f in ('runtime.txt','retry.request','restart.request','neo-model-status.json','neo-model-download.pid'):
        (LOG/f).unlink(missing_ok=True)
    token = secrets.token_urlsafe(32)
    gateway(token)
    # Jupyter runs only on loopback, behind the private session gateway.
    save(RUN/'lab.json',{'IdentityProvider':{'token':token},
        'ServerApp':{'ip':'127.0.0.1','port':8888,'port_retries':0,'allow_root':True,
        'base_url':'/jupyter/','allow_remote_access':True,'open_browser':False,
        'trust_xheaders':True,'root_dir':str(WORK)}})
    basic = {
        'gateway':(['nginx','-c',str(RUN/'nginx.conf'),'-g','daemon off;'],'gateway.log'),
        'dashboard':([PY,'-u','dashboard.py'],'neo-dashboard.log'),
        'lab':(['/opt/lab/bin/python','-m','jupyterlab','--config='+str(RUN/'lab.json')],'jupyter.log')}
    for k,args in basic.items():
        launch(k,*args)
    ready = False
    retry = not TEST
    def setup():
        note('Preparing Forge. JupyterLab can be used during setup.')
        launch('runtime',[PY,'-u','runtime.py'],'neo-runtime.log')
    setup()
    started = time.monotonic()
    attempts = 0
    after = started
    was_up = False
    next_check = {}
    while not stopping:
        now = time.monotonic()
        for k,args in basic.items():
            if services[k].poll() is not None and now>=next_check.get(k,0):
                print(k,'exited. Retrying. See',args[1], flush=True)
                launch(k,*args)
                next_check[k]=now+10
        if (LOG/'retry.request').exists():
            (LOG/'retry.request').unlink()
            retry = not TEST
            if not ready and 'runtime' not in services:
                setup()
        if retry and 'models' not in services:
            launch('models',[PY,'-u','download_models.py'],'neo-model-download.log')
            retry = False
        if 'models' in services and services['models'].poll() is not None:
            code = services.pop('models').returncode
            (LOG/'neo-model-download.pid').unlink(missing_ok=True)
            print('Model pass finished, exit',code,flush=True)
        if not ready:
            if 'runtime' not in services or services['runtime'].poll() is None:
                time.sleep(1)
                continue
            if services.pop('runtime').returncode:
                note('Forge setup paused. Check the runtime message and click Retry downloads.')
                continue
            try:
                storage()
                kernel=Path('/opt/lab/share/jupyter/kernels/forge/kernel.json')
                kernel.parent.mkdir(exist_ok=True,parents=True)
                save(kernel,{'argv':['/opt/venv/bin/python','-m','ipykernel_launcher','-f','{connection_file}'],
                             'display_name':'Forge Neo (GPU)','language':'python'})
            except (OSError,RuntimeError) as exc:
                note(f'Storage setup failed: {exc}. Check the volume in Jupyter, then click Retry downloads.')
                continue
            ready = True
            note('Preparing the Anima checkpoint, encoder and VAE')
        rows = read(LOG/'neo-model-status.json').get('models',[])
        if (LOG/'restart.request').exists():
            (LOG/'restart.request').unlink()
            stop(services.pop('forge',None))
            was_up,attempts,after = False,0,now
        proc = services.get('forge')
        if proc:
            up = online(7860)
            if up and not was_up:
                note('Forge online'+(' in recovery mode (extensions paused)' if attempts>=3 else ''))
                was_up=True
            if up:
                last_seen=now
            if (not was_up and now-spawned>420) or (was_up and not up and now-last_seen>120):
                note('Forge stopped responding')
                stop(proc)
            if proc.poll() is not None:
                services.pop('forge')
                if was_up and now-spawned>180:
                    attempts=0
                was_up=False
                attempts+=1
                after=now+min(20,attempts*3)
                note(f'Forge exited ({proc.returncode}). '+('Retrying…' if attempts<4 else 'Check logs and click Restart Forge.'))
        elif attempts<4 and now>=after and (core_ready(rows) or 'models' not in services or now-started>180):
            configure(rows, clean=attempts==2)
            cmd=['/opt/venv/bin/python','-u','launch.py','--server-name','127.0.0.1','--port','7860',
                 '--skip-prepare-environment','--skip-install','--ui-settings-file',str(ROOT/'config.json'),
                 '--ui-config-file',str(ROOT/'ui-config.json')]
            if TEST:
                cmd.append('--cpu')
            if attempts>=3:
                cmd.append('--disable-extra-extensions')
            note('Launching Forge'+(' in recovery mode' if attempts>=3 else ''))
            launch('forge',cmd,'neo-container.log',APP)
            spawned=now
        time.sleep(1)


if __name__=='__main__':
    signal.signal(signal.SIGINT,halt)
    signal.signal(signal.SIGTERM,halt)
    try:
        main()
    finally:
        for p in services.values():
            stop(p)
