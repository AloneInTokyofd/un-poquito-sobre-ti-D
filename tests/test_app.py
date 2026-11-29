import json
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import requests
import os
import monitor
from rich.console import Console
from io import StringIO
from app import create_app, QUESTIONS
from monitor import atomic_export, change_styles, format_answer


class SurveyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / 'test.sqlite3'
        self.app = create_app(dict(TESTING=True, SECRET_KEY='s'*40, ADMIN_TOKEN='a'*40,
            INVITATION_TOKEN='i'*40, REQUIRE_INVITATION=True, DATABASE_PATH=str(self.path), BASE_URL='http://localhost'))
        self.client = self.app.test_client()
        self.admin = {'Authorization': 'Bearer ' + 'a'*40}
        self.client.get('/i/' + 'i'*40)
        self.state = self.client.get('/api/state').json
        self.headers = {'X-CSRF-Token': self.state['csrf'], 'Origin': 'http://localhost'}

    def tearDown(self): self.tmp.cleanup()

    def save(self, qid=1, answer=None, position=1):
        return self.client.put(f'/api/answers/{qid}', json={'answer': answer or {'text': 'Mi peli ♡'}, 'position': position}, headers=self.headers)

    def test_save_modify_recover_and_export(self):
        self.assertEqual(self.save().status_code, 200)
        first = self.client.get('/api/state').json['responses']['favorite_movies_series']
        self.assertEqual(first['answer']['text'], 'Mi peli ♡')
        self.assertEqual(self.save(answer={'text':'Otra peli'}).status_code, 200)
        # Nueva instancia simula reinicio; la invitación recupera la misma sesión.
        restarted = create_app(dict(self.app.config)).test_client()
        restarted.get('/i/' + 'i'*40)
        recovered = restarted.get('/api/state').json
        after = recovered['responses']['favorite_movies_series']
        self.assertEqual(after['answer']['text'], 'Otra peli')
        self.assertEqual(first['confirmed_at'], after['confirmed_at'])
        self.assertNotEqual(first['updated_at'], after['updated_at'])
        self.assertEqual(recovered['position'], 1)
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute('SELECT count(*) FROM survey_answers').fetchone()[0], 1)
        export = self.client.get('/api/admin/export', headers=self.admin)
        self.assertIn('respuestas.json', export.headers['Content-Disposition'])
        self.assertEqual(export.json['sessions'][0]['answered'], 1)
        self.assertEqual(export.json['sessions'][0]['pending'], 26)
        self.assertEqual(export.json['sessions'][0]['responses']['favorite_movies_series'], after)

    def test_idempotency_and_empty_answer(self):
        self.save()
        before = self.client.get('/api/state').json['responses']
        self.save()
        self.assertEqual(before, self.client.get('/api/state').json['responses'])
        self.save(answer={'text':''})
        state = self.client.get('/api/state').json
        self.assertEqual(state['answered'], 0)
        self.assertEqual(state['pending'], 26)
        self.assertEqual(state['skipped'], 1)

    def test_authentication_csrf_and_revocation(self):
        outsider = self.app.test_client()
        for path in ('/', '/api/state'):
            self.assertEqual(outsider.get(path).status_code, 401)
        self.assertEqual(outsider.get('/i/wrong').status_code, 404)
        for path in ('/api/admin/responses','/api/admin/export'):
            self.assertEqual(self.client.get(path).status_code, 401)
            self.assertEqual(self.client.get(path, headers={'Authorization':'Bearer bad'}).status_code, 401)
        self.assertEqual(self.client.delete('/api/admin/responses').status_code, 401)
        self.assertEqual(self.client.put('/api/answers/1', json={'answer':{'text':'x'},'position':1}).status_code, 403)
        self.assertEqual(self.client.post('/api/progress', json={'position':0}, headers={**self.headers, 'Origin':'https://other.example'}).status_code, 403)
        # El token administrativo nunca se entrega a HTML/JS/estado.
        for path in ('/', '/static/js/survey.js', '/api/state'):
            with self.client.get(path) as response:
                self.assertNotIn('a'*40, response.get_data(as_text=True))
        self.app.config['INVITATION_TOKEN'] = 'n'*40
        self.assertEqual(self.client.get('/api/state').status_code, 401)

    def test_validation(self):
        bad = [({'text':'x'*4001},1), ({'text':42},1), ({'text':'x','unknown':[]},1), ({'colors':['a','b','c','d']},9), ({'choices':['Inventado']},16), ({'choices':['Sí','No']},20), ({'links':['https://evil.example']},2), ({'links':['javascript:alert(1)']},2), ({'links':['https://[oops']},2), ({'links':['https://youtube.com@evil.example']},2), ({'links':['https://youtube.com']},1), ({'colors':[23]},9)]
        for answer, qid in bad:
            with self.subTest(answer=answer, qid=qid): self.assertEqual(self.save(qid,answer).status_code, 400)
        for pos in (-1,28,True,'1'):
            self.assertEqual(self.save(position=pos).status_code, 400)
        self.assertEqual(self.save(qid=28).status_code, 404)
        self.assertEqual(self.client.post('/api/progress', data='no', content_type='application/json', headers=self.headers).status_code, 400)
        self.assertEqual(self.client.put('/api/answers/1',data='x'*25000,content_type='application/json',headers=self.headers).status_code,413)

    def test_optional_skip_finish_and_delete(self):
        self.save()
        self.client.post('/api/progress',json={'position':27},headers=self.headers)
        state = self.client.get('/api/state').json
        self.assertTrue(state['completed'])
        self.assertEqual(len(state['responses']),1)
        self.assertEqual(self.client.delete('/api/answers',headers=self.headers).status_code,200)
        state = self.client.get('/api/state').json
        self.assertEqual(state['responses'],{})
        self.assertEqual(state['position'],-1)
        self.assertFalse(state['completed'])
        self.save()
        self.assertEqual(self.client.delete('/api/admin/responses',headers=self.admin).status_code,200)
        self.assertEqual(self.client.get('/api/state').status_code,401)
        self.assertEqual(self.client.get('/api/admin/export',headers=self.admin).json['sessions'],[])

    def test_all_twenty_six_types_and_headers(self):
        for q in QUESTIONS:
            a={'text':f'Respuesta {q["id"]}'}
            if q['kind']=='music': a['links']=['https://open.spotify.com/track/example','https://youtu.be/example']
            if q['kind']=='colors': a['colors']=['Rosa','Azul','Lavanda']
            if q.get('options'): a['choices']=q['options'][:1 if q['kind']=='single' else 2]
            self.assertEqual(self.save(q['id'],a,q['id']).status_code,200)
        state=self.client.get('/api/state').json
        self.assertEqual(state['answered'],27)
        self.assertTrue(state['completed'])
        self.assertEqual(len(state['responses']),27)
        page=self.client.get('/')
        self.assertEqual(page.headers['Referrer-Policy'],'no-referrer')
        self.assertIn("frame-ancestors 'none'",page.headers['Content-Security-Policy'])
        self.assertIn('HttpOnly',self.client.get('/i/'+'i'*40).headers['Set-Cookie'])

    def test_monitor_export_and_changes(self):
        self.save()
        first=self.client.get('/api/admin/export',headers=self.admin).json
        sid=first['sessions'][0]['session_id']
        self.assertEqual(change_styles(None,first)[(sid,'favorite_movies_series')],'green')
        self.save(answer={'text':'Editada'})
        second=self.client.get('/api/admin/export',headers=self.admin).json
        self.assertEqual(change_styles(first,second)[(sid,'favorite_movies_series')],'yellow')
        self.assertEqual(change_styles(second,second),{})
        target=Path(self.tmp.name)/'respuestas.json'
        atomic_export(second,target)
        self.assertEqual(json.loads(target.read_text()),second)
        self.assertEqual(target.stat().st_mode & 0o777,0o600)
        self.assertIn('Editada',format_answer({'text':'Editada'}))
        with patch('monitor.os.replace',side_effect=OSError('disco')):
            with self.assertRaises(OSError): atomic_export(first,target)
        self.assertEqual(json.loads(target.read_text()),second)


    def test_monitor_reconnects_and_stops_cleanly(self):
        self.save()
        incoming = self.client.get('/api/admin/responses',headers=self.admin).json
        class Response:
            status_code = 200
            def json(self): return incoming
        class Client:
            headers = {}
            count = 0
            closed = False
            def get(self,*args,**kwargs):
                self.count += 1
                if self.count == 1: raise requests.ConnectionError('simulado')
                return Response()
            def close(self): self.closed = True
        fake = Client()
        target = Path(self.tmp.name)/'monitor.json'
        clock = iter(range(0,1000,31))
        sleeps = [0]
        def step(_):
            sleeps[0] += 1
            if sleeps[0] == 2: raise KeyboardInterrupt()
        class DummyLive:
            def __init__(self,**kwargs): pass
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def update(self,*args,**kwargs): pass
        with patch.dict(os.environ,{'SERVER_URL':'http://127.0.0.1:5000','ADMIN_TOKEN':'a'*40,'EXPORT_PATH':str(target)}), patch('monitor.requests.Session',return_value=fake), patch('monitor.Live',DummyLive), patch('monitor.Console',return_value=Console(file=StringIO())), patch('monitor.time.monotonic',side_effect=lambda:next(clock)), patch('monitor.time.sleep',side_effect=step):
            self.assertEqual(monitor.main(),0)
        self.assertEqual(fake.count,2)
        self.assertTrue(fake.closed)
        self.assertEqual(json.loads(target.read_text()),incoming)


    def test_direct_entry_creates_separate_sessions(self):
        self.app.config['REQUIRE_INVITATION'] = False
        first = self.app.test_client()
        second = self.app.test_client()
        page = first.get('/')
        self.assertEqual(page.status_code, 200)
        self.assertIn('Empezar', page.get_data(as_text=True))
        self.assertNotIn('Esta cosita es privada', page.get_data(as_text=True))
        one = first.get('/api/state').json
        two = second.get('/api/state').json
        self.assertNotEqual(one['session_id'], two['session_id'])
        self.assertNotEqual(one['csrf'], two['csrf'])
        headers = {'X-CSRF-Token':one['csrf'],'Origin':'http://localhost'}
        first.put('/api/answers/1',json={'answer':{'text':'Solo de la primera persona'},'position':1},headers=headers)
        self.assertEqual(first.get('/api/state').json['answered'],1)
        self.assertEqual(second.get('/api/state').json['responses'],{})
        self.assertEqual(first.get('/api/state').json['session_id'],one['session_id'])
        # Abrir el sitio no concede acceso administrativo.
        self.assertEqual(second.get('/api/admin/responses').status_code,401)
        self.assertEqual(second.put('/api/answers/1',json={'answer':{'text':'No'},'position':1},headers={'X-CSRF-Token':one['csrf']}).status_code,403)
        exported=self.client.get('/api/admin/responses',headers=self.admin).json
        self.assertIn(one['session_id'],[x['session_id'] for x in exported['sessions']])
        self.assertEqual(first.delete('/api/answers',headers=headers).status_code,200)
        self.assertEqual(first.get('/api/state').json['position'],-1)
        self.assertEqual(first.get('/api/state').headers['Netlify-CDN-Cache-Control'],'no-store')

    def test_static_netlify_build_contains_no_secrets(self):
        from build_static import build
        folder = Path(self.tmp.name)/'static-build'
        build('https://backend.example.com',folder)
        html=(folder/'index.html').read_text()
        self.assertIn('Un poquito más sobre ti',html)
        self.assertNotIn('{{',html)
        self.assertIn('/static/css/style.css',html)
        self.assertNotIn('a'*40,html)
        self.assertFalse((folder/'.env').exists())
        self.assertFalse((folder/'data').exists())
        rules=(folder/'_redirects').read_text()
        self.assertIn('/api/* https://backend.example.com/api/:splat 200!',rules)
        self.assertLess(rules.index('/api/admin/'),rules.index('/api/*'))
        self.assertTrue((folder/'static/images/cats/for-you.jpg').exists())
        (folder/'.env').write_text('old secret')
        build('https://backend.example.com',folder)
        self.assertFalse((folder/'.env').exists())
        for origin in ('', 'http://backend.example.com','https://u:secret@example.com','https://backend.example.com/path','https://backend.example.com\n/api/*'):
            with self.subTest(origin=origin), self.assertRaises(ValueError): build(origin,folder)


    def test_monitor_notifies_only_new_changes_and_completion(self):
        from monitor import notification_summary
        empty={'sessions':[]}
        self.assertIsNone(notification_summary(None,empty))
        self.save()
        initial=self.client.get('/api/admin/responses',headers=self.admin).json
        self.assertIsNone(notification_summary(None,initial))
        self.assertIn('nueva',notification_summary(empty,initial))
        self.assertIsNone(notification_summary(initial,initial))
        self.save(answer={'text':'Una respuesta diferente'})
        changed=self.client.get('/api/admin/responses',headers=self.admin).json
        self.assertIn('modificada',notification_summary(initial,changed))
        self.client.post('/api/progress',json={'position':27},headers=self.headers)
        finished=self.client.get('/api/admin/responses',headers=self.admin).json
        self.assertIn('finalizada',notification_summary(changed,finished))
        self.assertIsNone(notification_summary(finished,finished))


if __name__ == '__main__': unittest.main()
