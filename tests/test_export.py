import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import requests
import manage

ROOT = Path(__file__).resolve().parents[1]


class ExportTests(unittest.TestCase):
    def test_validates_export_and_rejects_error_json(self):
        valid = {'exported_at':'test','total_questions':26,'sessions':[{'session_id':'fixture','responses':{'favorite_songs':{'answer':{'items':['Test']}}}}]}
        self.assertIs(manage.validate_export(valid), valid)
        for data in [None, [], {'error':'denied'}, {'sessions':[]}, {**valid,'total_questions':True}, {**valid,'sessions':[{'session_id':'fixture','responses':{'bad':'invalid'}}]}]:
            with self.subTest(data=data), self.assertRaises(ValueError): manage.validate_export(data)

    def test_download_is_authenticated_and_failure_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'respuestas.json';original='{"previous":"test-only"}'
            path.write_text(original)
            env={'SERVER_URL':'https://fixture.example.invalid','ADMIN_TOKEN':'a'*40,'EXPORT_PATH':str(path)}
            class Response:
                status_code=200
                def json(self):return {'error':'not an export'}
            with patch.dict(os.environ,env),patch('manage.load_dotenv'),patch('sys.argv',['manage.py','export']),patch('manage.requests.request',return_value=Response()) as request:
                with self.assertRaises(SystemExit):manage.main()
                self.assertEqual(path.read_text(),original)
                self.assertEqual(request.call_args.kwargs['headers']['Authorization'],'Bearer '+'a'*40)
                self.assertFalse(request.call_args.kwargs['allow_redirects'])
            with patch.dict(os.environ,env),patch('manage.load_dotenv'),patch('sys.argv',['manage.py','export']),patch('manage.requests.request',side_effect=requests.ConnectionError()):
                with self.assertRaises(SystemExit):manage.main()
                self.assertEqual(path.read_text(),original)
            class ValidResponse:
                status_code=200
                def json(self):return {'exported_at':'test','total_questions':26,'sessions':[]}
            with patch.dict(os.environ,env),patch('manage.load_dotenv'),patch('sys.argv',['manage.py','export']),patch('manage.requests.request',return_value=ValidResponse()),patch('builtins.print'):
                manage.main()
            self.assertEqual(json.loads(path.read_text())['sessions'],[])
            self.assertEqual(path.stat().st_mode&0o777,0o600)
            backups=list((path.parent/'.codex-backups/exports').glob('respuestas-*.json'))
            self.assertEqual(len(backups),1)
            self.assertEqual(backups[0].read_text(),original)
            self.assertEqual(backups[0].stat().st_mode&0o777,0o600)

    def test_double_click_launcher_uses_its_own_project_directory(self):
        with tempfile.TemporaryDirectory(prefix='survey export space ') as folder:
            root=Path(folder);script=root/'Descargar respuestas.command'
            shutil.copy2(ROOT/script.name,script)
            (root/'.venv/bin').mkdir(parents=True)
            (root/'.venv/bin/python').symlink_to(sys.executable)
            (root/'manage.py').write_text("from pathlib import Path\nimport sys\nassert sys.argv[1:] == ['export']\nPath('respuestas.json').write_text('{}')\n")
            result=subprocess.run(['zsh',str(script)],cwd='/private/tmp',stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertTrue((root/'respuestas.json').is_file())
            (root/'manage.py').write_text('raise SystemExit(7)\n')
            failed=subprocess.run(['zsh',str(script)],stdin=subprocess.DEVNULL,capture_output=True,text=True,timeout=10)
            self.assertEqual(failed.returncode,7)
            self.assertEqual((root/'respuestas.json').read_text(),'{}')
