"""Exercise the actual publish step offline, including lost HTTP responses."""

from contextlib import chdir
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
# The isolated Python step is the last step. Keep the tests dependency-free.
PUBLISH = dedent(WORKFLOW.split('shell: python3 -I {0}\n        run: |\n')[1])
TAG = 'v0.1.0'
NAME = f'nekoruri-writing-style-{TAG}.zip'
ZIP = b'tested ZIP'
ASSET = {'id': 18, 'state': 'uploaded', 'name': NAME, 'uploader': {'login': 'github-actions[bot]'},
         'size': len(ZIP), 'digest': 'sha256:' + sha256(ZIP).hexdigest()}


class PublishTest(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(directory))
        self.enterContext(patch.dict(os.environ, {
            'GITHUB_REPOSITORY': 'owner/repo', 'GITHUB_REF_NAME': TAG, 'GITHUB_RUN_ID': '77',
            'TAG_OID': 'tag-object', 'GITHUB_SHA': 'commit', 'GH_TOKEN': 'offline',
        }, clear=True))
        Path('dist').mkdir()
        Path('dist/release-notes.md').write_text('更新履歴\n', encoding='utf-8')
        Path('dist', NAME).write_bytes(ZIP)
        self.release = None
        self.writes = []
        self.interrupt = None
        self.oid = 'tag-object'
        self.first_page = []
        self.list_status = 200
        self.move_after_upload = False

    def publish(self):
        with patch('http.client.HTTPSConnection', self.connect), patch('builtins.print'):
            exec(compile(PUBLISH, 'release.yml', 'exec'), {})

    def connect(self, host, timeout):
        self.host = host
        return self

    def request(self, method, url, body, headers):
        self.assertTrue(url.startswith('/repos/owner/repo/'))
        path = url.removeprefix('/repos/owner/repo/')
        self.assertEqual(self.host, 'uploads.github.com' if '/assets?' in path else 'api.github.com')
        self.status = 200
        if method != 'GET':
            self.writes.append(method + ' ' + path.split('?')[0])
        if path == f'git/ref/tags/{TAG}':
            result = {'object': {'sha': self.oid}}
        elif path.startswith('releases?per_page=100&page='):
            self.status = self.list_status
            result = self.first_page if path.endswith('=1') else []
            if len(result) < 100 and self.release:
                result = [*result, self.release]
        elif (method, path) == ('POST', 'releases'):
            self.assertIsNone(self.release)
            data = json.loads(body)
            self.assertTrue(data['draft'])
            self.assertEqual(data['target_commitish'], 'commit')
            self.release = dict(data, id=42, prerelease=False, assets=[],
                                author={'login': 'github-actions[bot]'})
            result = self.release
            self.status = 201
        elif (method, path) == ('GET', 'releases/42'):
            result = self.release
        elif (method, path) == ('POST', f'releases/42/assets?name={NAME}'):
            self.assertTrue(self.release['draft'])
            self.assertEqual(self.release['assets'], [])
            self.assertEqual(body, ZIP)
            result = ASSET.copy()
            self.release['assets'].append(result)
            if self.move_after_upload:
                self.oid = 'different'
            self.status = 201
        elif (method, path) == ('DELETE', 'releases/assets/18'):
            self.assertTrue(self.release['draft'])
            self.assertEqual(self.release['assets'][0]['state'], 'starter')
            self.release['assets'].clear()
            self.status, result = 204, None
        elif (method, path) == ('PATCH', 'releases/42'):
            self.assertTrue(self.release['draft'])
            self.assertEqual(self.release['assets'], [ASSET])
            self.assertEqual(json.loads(body), {'name': TAG, 'draft': False})
            self.release.update(name=TAG, draft=False, immutable=True)
            result = self.release
        else:
            self.fail(f'Unexpected request: {method} {path}')
        if method != 'GET' and self.writes[-1] == self.interrupt:
            raise TimeoutError('Response lost after server committed the change')
        self.response = BytesIO(json.dumps(result).encode())
        self.response.status = self.status

    def getresponse(self):
        return self.response

    def close(self):
        pass

    def leave_draft(self):
        self.interrupt = 'POST releases'
        with self.assertRaises(TimeoutError):
            self.publish()
        self.interrupt = None
        self.writes.clear()

    def test_retry_after_every_write_and_after_success(self):
        expected = ['POST releases', 'POST releases/42/assets', 'PATCH releases/42']
        for operation in expected:
            with self.subTest(operation=operation):
                self.release, self.writes, self.interrupt = None, [], operation
                with self.assertRaises(TimeoutError):
                    self.publish()
                self.interrupt = None
                self.publish()
                self.release.update(name='Edited title', body='追記')
                self.publish()
                self.assertEqual(self.writes, expected)
                self.assertEqual(self.release['body'], '追記')

    def test_resume_on_second_page_with_empty_starter(self):
        self.leave_draft()
        self.first_page = [{'tag_name': f'other-{i}', 'name': None} for i in range(100)]
        self.release['assets'] = [dict(ASSET, state='starter', size=0, digest=None)]
        self.publish()
        self.assertEqual(self.writes, ['DELETE releases/assets/18', 'POST releases/42/assets',
                                       'PATCH releases/42'])

    def test_tag_changed_after_upload_prevents_publication(self):
        self.move_after_upload = True
        with self.assertRaisesRegex(SystemExit, 'Tag changed'):
            self.publish()
        self.assertEqual(self.writes, ['POST releases', 'POST releases/42/assets'])
        self.assertTrue(self.release['draft'])

    def test_conflicts_never_write(self):
        self.leave_draft()
        for change in ({'name': 'manual'}, {'body': 'edited'}, {'author': {'login': 'other'}},
                       {'prerelease': True}, {'tag_name': 'v0.2.0'}, {'assets': [ASSET, ASSET]},
                       {'assets': [dict(ASSET, digest='sha256:bad')]},
                       {'assets': [dict(ASSET, state='starter')]},
                       {'assets': [dict(ASSET, state='starter', size=0, uploader={'login': 'other'})]},
                       {'assets': [dict(ASSET, name='unrelated', size=0, state='starter')]},
                       {'draft': False, 'immutable': True, 'assets': []},
                       {'draft': False, 'immutable': False, 'assets': [ASSET]},
                       {'draft': False, 'immutable': True, 'assets': [dict(ASSET, digest=None)]}):
            with self.subTest(change=change), patch.dict(self.release, change):
                with self.assertRaises(SystemExit):
                    self.publish()
        self.first_page = [self.release]
        with self.assertRaises(SystemExit):
            self.publish()
        self.assertEqual(self.writes, [])

    def test_lookup_error_or_tag_change_never_creates_release(self):
        self.list_status = 403
        with self.assertRaisesRegex(SystemExit, '403'):
            self.publish()
        self.list_status = 200
        self.oid = 'different'
        with self.assertRaisesRegex(SystemExit, 'Tag changed'):
            self.publish()
        self.assertEqual(self.writes, [])
