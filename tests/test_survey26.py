import json
import sqlite3
from contextlib import closing
from io import StringIO
from pathlib import Path
import unittest
from rich.console import Console
import test_app as baseline
from monitor import display, POLL_SECONDS, change_styles, format_answer
from survey_model import QUESTIONS, clean_answer


class NewSurveyTests(unittest.TestCase):
    setUp = baseline.SurveyTests.setUp
    tearDown = baseline.SurveyTests.tearDown
    save = baseline.SurveyTests.save
    def test_birthday_preserves_old_answers_during_schema_upgrade(self):
        self.assertEqual(self.save(1, {'items':['Prueba anterior']}).status_code, 200)
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute('ALTER TABLE survey_answers RENAME TO previous_answers')
            conn.execute("""CREATE TABLE survey_answers (
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                question_id INTEGER NOT NULL CHECK(question_id BETWEEN 1 AND 26),
                question_key TEXT NOT NULL, question_text TEXT NOT NULL,
                answer TEXT NOT NULL, confirmed_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY(session_id, question_id))""")
            conn.execute('INSERT INTO survey_answers SELECT * FROM previous_answers')
            conn.execute('DROP TABLE previous_answers')
            conn.commit()
        baseline.create_app(dict(self.app.config))
        self.assertEqual(self.save(27, {'text':'14 de febrero'}, 27).status_code, 200)
        state = self.client.get('/api/state').json
        self.assertEqual(state['responses']['date_of_birth']['answer']['text'], '14 de febrero')
        self.assertEqual(state['responses']['favorite_movies_series']['answer']['items'], ['Prueba anterior'])

    def test_conditional_save_and_removal(self):
        for qid,key,child,value in [(4,'plays_video_games','favorite_video_games',{'items':['Portal','Stardew Valley']}),
                                   (22,'likes_reading','favorite_book',{'text':'Libro de prueba'})]:
            answer={'choices':['Sí'],'followup':{child:value}}
            self.assertEqual(self.save(qid,answer).status_code,200)
            state=self.client.get('/api/state').json
            self.assertEqual(state['responses'][key]['answer']['followup'][child],{'text':'',**value})
            self.assertEqual(self.save(qid,{'choices':['Sí'],'followup':{'wrong':{'text':'bad'}}}).status_code,400)
            self.assertEqual(self.save(qid,{'choices':['No'],'followup':{child:value}}).status_code,200)
            self.assertEqual(self.client.get('/api/state').json['responses'][key]['answer'],{'text':'','choices':['No']})

    def test_legacy_database_rows_are_not_overwritten(self):
        sid=self.state['session_id']
        with closing(sqlite3.connect(self.path)) as conn:
            with conn:
                conn.execute('INSERT INTO answers VALUES (?,?,?,?,?,?,?)',(sid,1,'favorite_movies_and_series','Pregunta antigua',json.dumps({'text':'Respuesta antigua'}),'old','old'))
                conn.execute('UPDATE sessions SET position=20,completed_at=? WHERE id=?',('old',sid))
        self.assertEqual(self.save(1,{'items':['Una peli nueva']}).status_code,200)
        state=self.client.get('/api/state').json
        self.assertEqual(state['legacy_responses']['favorite_movies_and_series']['answer']['text'],'Respuesta antigua')
        self.assertEqual(state['responses']['favorite_movies_series']['answer']['items'],['Una peli nueva'])
        self.assertFalse(state['completed'])
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertEqual(conn.execute('SELECT answer FROM answers WHERE session_id=?',(sid,)).fetchone()[0],json.dumps({'text':'Respuesta antigua'}))

    def test_lists_and_conditional_monitor_export(self):
        self.save(2,{'items':['A','B'],'links':['https://youtu.be/example']},2)
        self.save(22,{'choices':['Sí'],'followup':{'favorite_book':{'text':'Libro de prueba'}}},22)
        incoming=self.client.get('/api/admin/export',headers=self.admin).json
        self.assertEqual(incoming['total_questions'],27)
        self.assertEqual(POLL_SECONDS,30)
        console=Console(file=StringIO(),width=160,color_system=None)
        console.print(display(incoming,True,'Prueba',30,'ahora',change_styles(None,incoming)))
        rendered=console.file.getvalue()
        self.assertIn('¿Cuál es tu libro favorito?',rendered)
        self.assertIn('Libro de prueba',rendered)
        self.assertIn('omitidas',rendered)
        self.assertIn('A\nB',format_answer({'items':['A','B']}))
        for data in [{'items':['x']*21},{'items':[None]},{'items':['x'*201]}]:
            self.assertEqual(self.save(1,data).status_code,400)

    def test_conditional_monitor_colors_followup_changes(self):
        self.save(22, {'choices':['Sí']}, 22)
        before=self.client.get('/api/admin/export',headers=self.admin).json
        self.save(22, {'choices':['Sí'],'followup':{'favorite_book':{'text':'Primero'}}}, 22)
        after=self.client.get('/api/admin/export',headers=self.admin).json
        sid=after['sessions'][0]['session_id']
        self.assertEqual(change_styles(before,after)[(sid,'favorite_book')],'green')
        self.save(22, {'choices':['Sí'],'followup':{'favorite_book':{'text':'Otro libro'}}}, 22)
        updated=self.client.get('/api/admin/export',headers=self.admin).json
        self.assertEqual(change_styles(after,updated)[(sid,'favorite_book')],'yellow')

    def test_progress_counts_skipped_and_keeps_history_when_going_back(self):
        self.save(1,{'items':['Una peli']})
        self.client.post('/api/progress',json={'position':5},headers=self.headers)
        self.client.post('/api/progress',json={'position':0},headers=self.headers)
        s=self.client.get('/api/state').json
        self.assertEqual((s['answered'],s['skipped'],s['pending']),(1,4,22))


class QuestionContractTests(unittest.TestCase):
    def test_exact_wording_order_identifiers_and_existing_cat_assets(self):
        expected = ['Me dijiste que te gustaba mucho ver series y pelis, pero nunca me dijiste cuáles, ¿cuáles son tus favoritas?', '¿Cuáles son tus canciones favoritas?', '¿Qué cosas te gustaban mucho de chiquita?', '¿Juegas algún videojuego?', '¿Qué cosas te gustaría aprender?', '¿Qué lugar tienes muchas ganas de conocer?', '¿Cómo sería un día perfecto para ti?', '¿Hay alguna película que te haya marcado mucho?', '¿Cuáles son tus colores favoritos?', 'Si pudieras armar el ramo de flores más bonito del mundo, ¿qué flores tendría?', '¿Qué dulces o chocolates te gustan?', '¿Tienes algún personaje favorito?', '¿Hay algún aroma o perfume que te guste mucho?', '¿Qué géneros de música te gustan más?', '¿Tienes alguna caricatura favorita de cuando eras pequeña?', '¿Qué película te gustaría volver a ver como si fuera la primera vez?', '¿Qué tipo de ropa te gusta usar?', '¿Tienes alguna marca que te guste mucho?', '¿Qué te gusta tomar? Tipo café, frappés, jugos, etc.', '¿Te gustan los regalos hechos a mano?', '¿Hay algún artista al que te gustaría ver en concierto?', '¿Te gusta leer?', '¿Qué tipo de accesorios sueles usar?', '¿Qué cosas te gusta tener para decorar tu cuarto?', '¿Hay alguna frase de una película, serie o canción que te guste mucho?', '¿Qué actividades disfrutas más cuando sales?', '¿Cuándo naciste?']
        self.assertEqual([q['text'] for q in QUESTIONS], expected)
        self.assertEqual([q['id'] for q in QUESTIONS],list(range(1,28)))
        keys=[q['key'] for q in QUESTIONS]+[q['followup']['key'] for q in QUESTIONS if q.get('followup')]
        self.assertEqual(len(keys),len(set(keys)))
        self.assertEqual(QUESTIONS[3]['followup']['text'],'¿Cuáles juegas o cuáles son tus favoritos?')
        self.assertEqual(QUESTIONS[21]['followup']['text'],'¿Cuál es tu libro favorito?')
        root=Path(__file__).resolve().parents[1]
        for q in QUESTIONS:
            self.assertTrue((root/'static/images/cats'/(q.get('cat_image') or q['cat']+'.svg')).is_file())
