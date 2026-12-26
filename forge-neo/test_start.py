import json
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
import start


class Boot(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        p=patch.multiple(start,ROOT=self.root,APP=self.root/'app')
        p.start()
        self.addCleanup(p.stop)
        (start.APP/'modules').mkdir(parents=True)
        (start.APP/'modules/launch_utils.py').write_text('VERSION_UID: str = "PY313"')
        (start.APP/'extensions/sd-dynamic-prompts').mkdir(parents=True)

    def test_seed_once(self):
        start.storage()
        w=start.APP/'extensions/sd-dynamic-prompts/wildcards'
        self.assertEqual({f.name:f.read_text() for f in w.iterdir()},
                         {'INTERCHANGE.txt':'','POSES.txt':'','EXTRA.txt':''})
        (w/'POSES.txt').write_text('leaning')
        start.storage()
        self.assertEqual((w/'POSES.txt').read_text(),'leaning')

    def test_backup_invalid_settings_and_keep_edits(self):
        c=self.root/'config.json'
        c.write_text('{"broken":')
        start.configure([])
        self.assertEqual(next(self.root.glob('settings-backup-*/config.json')).read_text(),'{"broken":')
        data=json.loads(c.read_text())
        self.assertEqual(data['VERSION_UID'],'PY313')
        data['theme']='test'
        c.write_text(json.dumps(data))
        start.configure([])
        self.assertEqual(json.loads(c.read_text())['theme'],'test')

    def test_ready_before_extras(self):
        specs=json.loads((start.HERE/'models.json').read_text())
        self.assertEqual(len(specs),9)
        rows=[dict(specs[i],status='downloaded') for i in [0,2,3]]
        self.assertTrue(start.core_ready(rows))
        self.assertFalse(start.core_ready(rows[1:]))
        start.configure(rows)
        self.assertEqual(len(start.read(self.root/'config.json')['forge_additional_modules']),2)

    def test_separate_volume_and_no_runtime_rename(self):
        import errno
        import os
        import storage_layout as layout
        seed = self.root/'seed'
        for rel,_ in layout.MOUNTS:
            src=start.APP/rel
            src.mkdir(parents=True, exist_ok=True)
            (src/'example.txt').write_text('bundled')
        with patch('os.rename',side_effect=OSError(errno.EXDEV,'Invalid cross-device link')):
            layout.stage_image(start.APP,seed)
            with tempfile.TemporaryDirectory(dir='/dev/shm') as tmp:
                volume=Path(tmp)
                (volume/'models').mkdir()
                (volume/'models/example.txt').write_text('mine')
                for _ in range(2):
                    layout.attach(start.APP,volume,seed)
                    for rel,dest in layout.MOUNTS:
                        self.assertTrue((start.APP/rel).is_symlink())
                        self.assertTrue(os.path.samefile(start.APP/rel,volume/dest))
                    self.assertEqual((start.APP/'models/example.txt').read_text(),'mine')
                    self.assertEqual((start.APP/'output/example.txt').read_text(),'bundled')
                    (start.APP/layout.WILDCARDS/'POSES.txt').write_text('edited')
                self.assertEqual((volume/layout.WILDCARDS/'POSES.txt').read_text(),'edited')

    def test_unexpected_directory_is_preserved(self):
        model=start.APP/'models'
        model.mkdir()
        (model/'old').write_text('keep')
        with self.assertRaisesRegex(RuntimeError,'Left intact'):
            start.storage()
        self.assertEqual((model/'old').read_text(),'keep')
