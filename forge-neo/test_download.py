import hashlib
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import download_models as d
import start


def weights():
    h=json.dumps({'weights':{'shape':[3],'dtype':'U8','data_offsets':[0,3]}}).encode()
    return struct.pack('<Q',len(h))+h+b'abc'


def response(payload,offset=0):
    f=io.BytesIO(payload[offset:])
    f.headers={'Content-Length':str(len(payload)-offset),'Content-Range':f'bytes {offset}-{len(payload)-1}/{len(payload)}'}
    f.status=206 if offset else 200
    return f


def model(s):
    v=int(s.get('version_id','99'))
    return {'id':s['model_id'],'type':s['kind'],'modelVersions':[
        {'id':v,'baseModel':'Anima','files':[{'type':'Model','primary':True,
          'name':str(s['model_id'])+'.safetensors','downloadUrl':f'https://civitai.com/api/download/models/{v}',
          'hashes':{'SHA256':hashlib.sha256(weights()).hexdigest()}}]}]}


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        p=patch.multiple(d,ROOT=self.root,LOG=self.root/'logs')
        p.start()
        self.addCleanup(p.stop)

    def test_resume_and_range_ignored(self):
        data=weights()
        for offset in (0,9):
            dest=self.root/'a.safetensors'
            dest.with_suffix('.part').write_bytes(data[:9])
            with patch.object(d,'request',return_value=response(data,offset)) as req:
                d.transfer(dest,{'url':'source'},lambda **kw:None)
                req.assert_called_once_with('source',9)
                self.assertEqual(dest.read_bytes(),data)

    def test_mismatch_and_truncation(self):
        dest=self.root/'a.safetensors'
        dest.write_bytes(weights()[:-1])
        self.assertFalse(d.valid(dest,{}))
        dest.write_bytes(weights())
        self.assertFalse(d.valid(dest,{'sha':'0'*64}))
        self.assertFalse(d.valid(dest,{'format':'pth'}))

    def test_exact_pin(self):
        spec=d.SPECS[4]
        self.assertEqual(d.select(spec,model(spec),'3370060')['version_id'],3370060)
        with self.assertRaises(d.Problem):
            d.select(spec,model(spec),'123')

    def test_no_credentials_forwarded(self):
        with patch.dict('os.environ',CIVITAI_API_KEY='cv',HF_TOKEN='hf'), patch.object(d,'urlopen') as op:
            for host,token in [('civitai.com','cv'),('huggingface.co','hf')]:
                d.request('https://'+host)
                req=op.call_args.args[0]
                self.assertEqual(req.unredirected_hdrs['Authorization'],'Bearer '+token)
                self.assertNotIn('Authorization',req.headers)
            with self.assertRaises(d.Problem):
                d.request('https://unrelated.invalid/')

    def test_all_nine_cached(self):
        def fake(url,offset=0):
            if url.startswith(d.CIV):
                spec=next(s for s in d.SPECS if str(s.get('model_id'))==url.split('/')[-1])
                return response(json.dumps(model(spec)).encode())
            return response(weights(),offset)
        specs=[dict(s,sha=hashlib.sha256(weights()).hexdigest()) for s in d.SPECS]
        with patch.object(d,'SPECS',specs),patch.object(d,'request',side_effect=fake) as req:
            self.assertEqual(d.main(),0)
            rows=d.read(d.LOG/'neo-model-status.json')['models']
            self.assertEqual(len(rows),9)
            self.assertTrue(start.core_ready(rows))
            req.reset_mock()
            self.assertEqual(d.main(),0)
            req.assert_not_called()
            self.assertFalse((d.LOG/'neo-model-download.pid').exists())
