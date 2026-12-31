import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

import runtime as rt


DATA = b'example runtime chunk'
SHA = hashlib.sha256(DATA).hexdigest()
PART = (0, (len(DATA), SHA))


def response(data, offset=None):
    stream = io.BytesIO(data)
    stream.status = 200 if offset is None else 206
    stream.headers = {} if offset is None else {
        'Content-Range': f'bytes {offset}-{offset+len(data)-1}/{len(DATA)}'}
    return stream


class Runtime(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.multiple(
            rt, HERE=root, CACHE=root/'parts', MARK=root/'ready', LOG=root,
            STATUS=root/'runtime.txt', progress={}, total=len(DATA), last=0))
        rt.CACHE.mkdir()
        self.file = rt.CACHE/'part-0000'
        self.partial = self.file.with_suffix('.partial')
        self.urlopen = self.enterContext(patch.object(rt, 'urlopen'))
        self.enterContext(patch.object(rt.time, 'sleep'))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def transfer(self):
        return rt.transfer(0, len(DATA), SHA, 'private-token')

    def test_interrupted_download_resumes_and_credentials_do_not_redirect(self):
        self.urlopen.side_effect = [response(DATA[:7]), response(DATA[7:], 7)]
        with self.assertRaises(rt.Issue):
            self.transfer()
        self.assertFalse(self.file.exists())
        self.assertEqual(self.partial.read_bytes(), DATA[:7])
        self.assertEqual(self.transfer().read_bytes(), DATA)
        self.assertFalse(self.partial.exists())
        initial, resumed = [call.args[0] for call in self.urlopen.call_args_list]
        self.assertEqual(initial.get_header('Range'), f'bytes=0-{len(DATA)-1}')
        self.assertEqual(resumed.get_header('Range'), f'bytes=7-{len(DATA)-1}')
        self.assertEqual(resumed.unredirected_hdrs['Authorization'], 'Bearer private-token')
        self.assertNotIn('Authorization', resumed.headers)

    def test_bounded_ranges_reuse_token_and_clip_last_request(self):
        self.urlopen.side_effect = [response(b'{"token":"private-token"}'),
            response(DATA[:8],0), response(DATA[8:16],8), response(DATA[16:],16)]
        with patch.object(rt,'RANGE_BYTES',8):
            self.assertEqual(rt.download(PART).read_bytes(), DATA)
        calls = self.urlopen.call_args_list
        self.assertEqual([call.args[0].get_header('Range') for call in calls],
                         [None,'bytes=0-7','bytes=8-15',f'bytes=16-{len(DATA)-1}'])
        self.assertTrue(all(0 < call.kwargs['timeout'] <= 30 for call in calls))

    def test_timeout_during_range_resumes_from_last_written_byte(self):
        stalled=response(DATA[8:16],8)
        reads=iter([DATA[8:11],TimeoutError('read timeout')])
        def read(count):
            item=next(reads)
            if isinstance(item,Exception):
                raise item
            return item
        stalled.read=read
        self.urlopen.side_effect = [response(b'{"token":"initial"}'),
            response(DATA[:8],0),stalled,response(b'{"token":"refreshed"}'),
            response(DATA[11:19],11),response(DATA[19:],19)]
        with patch.object(rt,'RANGE_BYTES',8):
            self.assertEqual(rt.download(PART).read_bytes(),DATA)
        self.assertTrue(stalled.closed)
        self.assertEqual(self.urlopen.call_args_list[4].args[0].get_header('Range'),'bytes=11-18')
        self.assertFalse(self.partial.exists())

    def test_first_request_range_rejected_falls_back_once(self):
        self.urlopen.side_effect=[HTTPError('https://test.invalid/',416,'Range',{},None),response(DATA)]
        self.assertEqual(self.transfer().read_bytes(),DATA)
        self.assertIsNone(self.urlopen.call_args_list[1].args[0].get_header('Range'))

    def test_wrong_range_end_or_total_is_rejected(self):
        for header in ['bytes 0-9/21','bytes 0-7/99']:
            with self.subTest(header=header),patch.object(rt,'RANGE_BYTES',8):
                reply=response(DATA[:8],0)
                reply.headers['Content-Range']=header
                self.urlopen.return_value=reply
                with self.assertRaisesRegex(rt.Issue,'Unexpected byte range'):
                    self.transfer()
                self.assertFalse(self.file.exists())

    def test_full_response_replaces_partial_if_range_ignored(self):
        self.partial.write_bytes(b'old prefix')
        self.urlopen.return_value = response(DATA)
        with patch.object(rt,'RANGE_BYTES',4):
            self.assertEqual(self.transfer().read_bytes(), DATA)
        self.urlopen.assert_called_once()
        self.assertFalse(self.partial.exists())

    def test_rejected_or_invalid_range_discards_partial(self):
        for reply, error in [(HTTPError('https://test.invalid/', 416, 'Range', {}, None), HTTPError),
                             (response(DATA[4:], 4), rt.Issue)]:
            with self.subTest(error=error):
                self.partial.write_bytes(DATA[:2])
                self.urlopen.side_effect = [reply]
                with self.assertRaises(error):
                    self.transfer()
                self.assertFalse(self.partial.exists())
                self.assertFalse(self.file.exists())

    def test_wrong_digest_never_promoted(self):
        self.urlopen.return_value = response(b'x' * len(DATA))
        with self.assertRaisesRegex(rt.Issue, 'digest mismatch'):
            self.transfer()
        self.assertFalse(self.file.exists())
        self.assertFalse(self.partial.exists())

    def test_only_verified_cache_hits_skip_download(self):
        self.partial.write_bytes(DATA)
        self.assertEqual(self.transfer(), self.file)
        self.assertFalse(self.partial.exists())
        self.assertEqual(rt.download(PART).read_bytes(), DATA)
        self.urlopen.assert_not_called()
        self.file.write_bytes(b'x' * len(DATA))
        self.urlopen.return_value = response(DATA)
        self.assertEqual(self.transfer().read_bytes(), DATA)
        self.urlopen.assert_called_once()

    def test_installed_runtime_skips_registry_and_extraction(self):
        lock = json.dumps({'parts': [PART[1]]}).encode()
        (rt.HERE/'runtime.json').write_bytes(lock)
        rt.MARK.write_text(hashlib.sha256(lock).hexdigest())
        python = rt.HERE/'fake-python'
        python.touch()
        with patch.object(rt, 'Path', return_value=python), patch.object(rt, 'extract') as extract:
            rt.install()
            extract.assert_not_called()
        self.urlopen.assert_not_called()
        self.assertIn('cached', rt.STATUS.read_text())

    def test_retry_logs_omit_private_urls_and_tokens(self):
        url = 'https://test.invalid/object?sig=private-signature'

        def request(req, timeout):
            if req.full_url == rt.TOKEN_URL:
                return response(b'{"token":"private-token"}')
            if self.urlopen.call_count == 2:
                raise TimeoutError(url)
            raise HTTPError(url, 503, 'Bearer private-token', {}, None)

        self.urlopen.side_effect = request
        with self.assertRaises(rt.Issue) as caught:
            rt.download(PART)
        log = self.output.getvalue() + str(caught.exception)
        self.assertIn('TimeoutError', log)
        self.assertIn('503', log)
        self.assertNotIn('private-token', log)
        self.assertNotIn('private-signature', log)
        self.assertNotIn('test.invalid', log)


if __name__ == '__main__':
    unittest.main()
