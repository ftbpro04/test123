"""Optional public metadata check. No user credentials or model payloads needed."""
import json
from download_models import SPECS, resolve, request, ROOT, Problem
from urllib.error import HTTPError

(ROOT/'metadata').mkdir(parents=True,exist_ok=True)
for s in SPECS:
    try:
        m=resolve(s)
        if 'model_id' in s:
            print(s['name'],'Civitai metadata OK',m['version_id'],m.get('baseModel'))
        else:
            with request(m['url'],1) as r:
                data=r.read(10)
                print(s['name'],'HTTP',r.status,len(data),'bytes sampled',r.headers.get('Content-Range',''))
    except Problem as e:
        print(s['name'],str(e))
    except HTTPError as e:
        print(s['name'],'HTTP',e.code)
    except Exception as e:
        print(s['name'],type(e).__name__)
