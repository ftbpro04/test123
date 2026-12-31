"""Offline check inside a freshly launched production container without network."""
import http.client
import json
import ssl
import time
from pathlib import Path
from urllib.parse import urlsplit


def check():
    path=Path('/tmp/neo-v3/link')
    if not path.is_file():
        return False
    url=path.read_text()
    assert url.startswith('https://192.0.2.1:43210/open/'), 'Vast port mapping ignored'
    def get(uri,cookie=''):
        c=http.client.HTTPSConnection('127.0.0.1',18080,timeout=4,context=ssl._create_unverified_context())
        try:
            c.request('GET',uri,headers={'Cookie':cookie})
            r=c.getresponse()
            return r.status, r.read(), r.getheader('Set-Cookie','').split(';')[0]
        finally:
            c.close()
    code,_,cookie=get(urlsplit(url).path)
    assert code==302 and cookie
    code,data,_=get('/_neo/api/status',cookie)
    if code!=200:
        return False
    state=json.loads(data)
    if not state['services']['jupyter'] or not state.get('runtime_step'):
        return False
    if get('/jupyter/api/status',cookie)[0]!=200:
        return False
    # Check the downloader's actual output rather than the dashboard's fallback rows.
    status=Path('/workspace/logs/neo-model-status.json')
    if not status.is_file():
        return False
    rows=json.loads(status.read_text())['models']
    assert len(rows)==9 and any(row['status']!='queued' for row in rows)
    assert not Path('/opt/neo-runtime-ready').exists()
    return True


for attempt in range(50):
    try:
        if check():
            print('Offline dashboard and Jupyter ready before any runtime files. Nine download tasks registered.')
            break
    except (OSError,http.client.HTTPException,json.JSONDecodeError):
        pass
    time.sleep(1)
else:
    raise SystemExit('The offline launcher did not initialize in time')
