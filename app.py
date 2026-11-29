"""Encuesta privada. Las respuestas se escriben solo al confirmar."""
import hashlib
import hmac
import json
import logging
import os
import secrets
import sqlite3
import uuid
from datetime import datetime, timezone, timedelta
from functools import wraps
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

import click
from dotenv import load_dotenv
from flask import Flask, abort, jsonify, redirect, render_template, request, session
from werkzeug.exceptions import HTTPException

ROOT = Path(__file__).resolve().parent
from survey_model import QUESTIONS, TOTAL, SURVEY_VERSION, clean_answer as validate_answer, statistics
BY_ID = {q['id']: q for q in QUESTIONS}
load_dotenv(ROOT / '.env')


def same_secret(left, right):
    return hmac.compare_digest(left.encode('utf-8'), right.encode('utf-8'))


def now():
    return datetime.now(timezone.utc).isoformat(timespec='microseconds')


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.getenv('SECRET_KEY', ''),
        ADMIN_TOKEN=os.getenv('ADMIN_TOKEN', ''),
        INVITATION_TOKEN=os.getenv('INVITATION_TOKEN', ''),
        REQUIRE_INVITATION=os.getenv('REQUIRE_INVITATION', 'false').lower() == 'true',
        PERMANENT_SESSION_LIFETIME=timedelta(days=90),
        DATABASE_PATH=os.getenv('DATABASE_PATH', str(ROOT / 'data/respuestas.sqlite3')),
        BASE_URL=os.getenv('BASE_URL', 'http://127.0.0.1:5000').rstrip('/'),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Strict',
        SESSION_COOKIE_SECURE=os.getenv('COOKIE_SECURE', 'false').lower() == 'true',
        MAX_CONTENT_LENGTH=24000,
    )
    if config:
        app.config.update(config)
    required_secrets = ['SECRET_KEY', 'ADMIN_TOKEN']
    if app.config['REQUIRE_INVITATION']:
        required_secrets.append('INVITATION_TOKEN')
    for name in required_secrets:
        if len(app.config[name]) < 32:
            raise RuntimeError(f'Configura {name} con al menos 32 caracteres aleatorios en .env.')
    configured_secrets = [app.config[k] for k in ('SECRET_KEY', 'ADMIN_TOKEN', 'INVITATION_TOKEN') if app.config[k]]
    if len(set(configured_secrets)) != len(configured_secrets):
        raise RuntimeError('SECRET_KEY, ADMIN_TOKEN e INVITATION_TOKEN deben ser distintos.')
    db_path = Path(app.config['DATABASE_PATH'])
    if not db_path.is_absolute():
        db_path = ROOT / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def db():
        conn = sqlite3.connect(db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA secure_delete=ON')
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def invitation_hash():
        return hashlib.sha256(app.config['INVITATION_TOKEN'].encode()).hexdigest()

    with db() as conn:
        conn.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY, invitation_hash TEXT UNIQUE NOT NULL,
                position INTEGER NOT NULL DEFAULT -1,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                completed_at TEXT
            );
            CREATE TABLE IF NOT EXISTS answers (
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                question_id INTEGER NOT NULL CHECK(question_id BETWEEN 1 AND 20),
                question_key TEXT NOT NULL, question_text TEXT NOT NULL,
                answer TEXT NOT NULL, confirmed_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY (session_id, question_id)
            );
            CREATE TABLE IF NOT EXISTS survey_answers (
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                question_id INTEGER NOT NULL CHECK(question_id >= 1),
                question_key TEXT NOT NULL, question_text TEXT NOT NULL,
                answer TEXT NOT NULL, confirmed_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY (session_id, question_id)
            );
            CREATE TABLE IF NOT EXISTS survey_progress (
                session_id TEXT PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
                position INTEGER NOT NULL DEFAULT -1, visited INTEGER NOT NULL DEFAULT 0,
                completed_at TEXT
            );
        """)
        # Preserve existing answers while removing the old fixed question limit.
        schema = conn.execute("SELECT sql FROM sqlite_master WHERE name='survey_answers'").fetchone()[0]
        if 'BETWEEN 1 AND 26' in schema:
            conn.execute("ALTER TABLE survey_answers RENAME TO survey_answers_previous")
            conn.execute("""CREATE TABLE survey_answers (
                session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                question_id INTEGER NOT NULL CHECK(question_id >= 1),
                question_key TEXT NOT NULL, question_text TEXT NOT NULL,
                answer TEXT NOT NULL, confirmed_at TEXT NOT NULL, updated_at TEXT NOT NULL,
                PRIMARY KEY (session_id, question_id))""")
            conn.execute("INSERT INTO survey_answers SELECT * FROM survey_answers_previous")
            conn.execute("DROP TABLE survey_answers_previous")

    def current(create=False):
        sid = session.get('sid')
        row = None
        if sid:
            with db() as conn:
                row = conn.execute('SELECT * FROM sessions WHERE id=?', (sid,)).fetchone()
            if row:
                valid_invitation = row['invitation_hash'] == invitation_hash()
                valid_open_session = not app.config['REQUIRE_INVITATION'] and row['invitation_hash'].startswith('open:')
                if valid_invitation or valid_open_session:
                    return row
        if create and not app.config['REQUIRE_INVITATION']:
            # Cada navegador tiene una sesión independiente. Abrir el enlace no
            # da acceso a las respuestas de alguien que lo abrió antes.
            sid = str(uuid.uuid4())
            timestamp = now()
            with db() as conn:
                conn.execute('INSERT INTO sessions(id, invitation_hash, created_at, updated_at) VALUES (?,?,?,?)',
                             (sid, 'open:' + secrets.token_hex(32), timestamp, timestamp))
                row = conn.execute('SELECT * FROM sessions WHERE id=?', (sid,)).fetchone()
            session.clear()
            session['sid'] = sid
            session['csrf'] = secrets.token_urlsafe(32)
            session.permanent = True
            return row
        session.clear()
        abort(401, description='Vuelve a abrir la página para continuar.')

    def csrf():
        expected = session.get('csrf', '')
        provided = request.headers.get('X-CSRF-Token', '')
        if not expected or not same_secret(expected, provided):
            abort(403, description='Recarga la página e inténtalo de nuevo.')
        # No CORS; rechazar solicitudes desde otro origen, incluso con token.
        origin = request.headers.get('Origin')
        if origin and origin != app.config['BASE_URL']:
            abort(403, description='Origen no permitido.')

    def admin(fn):
        @wraps(fn)
        def protected(*args, **kwargs):
            auth = request.headers.get('Authorization', '')
            if not same_secret(auth, 'Bearer ' + app.config['ADMIN_TOKEN']):
                abort(401, description='Token administrativo requerido.')
            return fn(*args, **kwargs)
        return protected

    def payload():
        value = request.get_json(silent=True)
        if not isinstance(value, dict):
            abort(400, description='Se esperaba un objeto JSON.')
        return value

    def position(value):
        if type(value) is not int or not 0 <= value <= TOTAL:
            abort(400, description='Posición de encuesta no válida.')
        return value

    def clean_answer(q, value):
        try:
            return validate_answer(q, value)
        except ValueError as exc:
            abort(400, description=str(exc))

    def snapshot(row, conn):
        def responses_from(table):
            return {a['question_key']: dict(question_id=a['question_id'], question=a['question_text'],
                answer=json.loads(a['answer']), confirmed_at=a['confirmed_at'], updated_at=a['updated_at'], session_id=a['session_id'])
                for a in conn.execute(f'SELECT * FROM {table} WHERE session_id=? ORDER BY question_id', (row['id'],))}
        responses = responses_from('survey_answers')
        previous = responses_from('answers')
        progress = conn.execute('SELECT * FROM survey_progress WHERE session_id=?', (row['id'],)).fetchone()
        pos = progress['position'] if progress else -1
        visited = progress['visited'] if progress else 0
        completed = progress['completed_at'] if progress and pos == TOTAL else None
        result = dict(session_id=row['id'], survey_version=SURVEY_VERSION, position=pos,
            visited=visited, completed=bool(completed), completed_at=completed,
            updated_at=row['updated_at'], responses=responses, **statistics(responses, visited))
        if previous:
            result['legacy_responses'] = previous
            result['legacy_progress'] = dict(position=row['position'], completed_at=row['completed_at'])
        return result

    def update_progress(conn, sid, pos, timestamp):
        conn.execute("""INSERT INTO survey_progress(session_id,position,visited,completed_at) VALUES (?,?,?,?)
            ON CONFLICT(session_id) DO UPDATE SET position=excluded.position,
            visited=MAX(survey_progress.visited,excluded.visited),completed_at=excluded.completed_at""",
            (sid, pos, pos, timestamp if pos == TOTAL else None))
        conn.execute('UPDATE sessions SET updated_at=? WHERE id=?', (timestamp, sid))

    @app.after_request
    def secure(response):
        response.headers.update({
            'Cache-Control': 'private, no-store', 'Netlify-CDN-Cache-Control': 'no-store',
            'CDN-Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer',
            'X-Content-Type-Options': 'nosniff', 'X-Frame-Options': 'DENY',
            'Permissions-Policy': 'geolocation=(), camera=(), microphone=()',
            'Content-Security-Policy': "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
        })
        if app.config['SESSION_COOKIE_SECURE']:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        return response

    @app.errorhandler(HTTPException)
    def error(exc):
        if request.path.startswith('/api/'):
            return jsonify(error=exc.description), exc.code
        return render_template('unavailable.html'), exc.code

    @app.get('/healthz')
    def health():
        return jsonify(status='ok')

    @app.get('/i/<token>')
    def invite(token):
        if not app.config['INVITATION_TOKEN'] or not same_secret(token, app.config['INVITATION_TOKEN']):
            abort(404)
        timestamp = now()
        with db() as conn:
            conn.execute('INSERT OR IGNORE INTO sessions(id, invitation_hash, created_at, updated_at) VALUES (?,?,?,?)',
                         (str(uuid.uuid4()), invitation_hash(), timestamp, timestamp))
            row = conn.execute('SELECT id FROM sessions WHERE invitation_hash=?', (invitation_hash(),)).fetchone()
        session.clear()
        session['sid'] = row['id']
        session['csrf'] = secrets.token_urlsafe(32)
        return redirect('/', code=303)

    @app.get('/')
    def index():
        current(create=True)
        return render_template('index.html')

    @app.get('/api/state')
    def state():
        row = current(create=True)
        with db() as conn:
            result = snapshot(row, conn)
        return jsonify(**result, csrf=session['csrf'], questions=QUESTIONS)

    @app.put('/api/answers/<int:qid>')
    def answer(qid):
        row = current()
        csrf()
        if qid not in BY_ID:
            abort(404)
        value = payload()
        if set(value) != {'answer', 'position'}:
            abort(400, description='Faltan datos de la respuesta.')
        pos = position(value['position'])
        q = BY_ID[qid]
        result = clean_answer(q, value['answer'])
        timestamp = now()
        encoded = json.dumps(result, ensure_ascii=False, sort_keys=True)
        with db() as conn:
            conn.execute("""
                INSERT INTO survey_answers VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(session_id, question_id) DO UPDATE SET
                answer=excluded.answer, updated_at=excluded.updated_at
                WHERE survey_answers.answer != excluded.answer
            """, (row['id'], qid, q['key'], q['text'], encoded, timestamp, timestamp))
            update_progress(conn, row['id'], pos, timestamp)
        return jsonify(saved=True)

    @app.post('/api/progress')
    def progress():
        row = current()
        csrf()
        value = payload()
        if set(value) != {'position'}:
            abort(400)
        pos = position(value['position'])
        timestamp = now()
        with db() as conn:
            update_progress(conn, row['id'], pos, timestamp)
        return jsonify(saved=True)

    @app.delete('/api/answers')
    def erase_own():
        row = current()
        csrf()
        with db() as conn:
            conn.execute('DELETE FROM answers WHERE session_id=?', (row['id'],))
            conn.execute('DELETE FROM survey_answers WHERE session_id=?', (row['id'],))
            conn.execute('DELETE FROM survey_progress WHERE session_id=?', (row['id'],))
            conn.execute('UPDATE sessions SET position=-1, completed_at=NULL, updated_at=? WHERE id=?', (now(), row['id']))
        return jsonify(deleted=True)

    @app.get('/api/admin/responses')
    @app.get('/api/admin/export')
    @admin
    def export():
        with db() as conn:
            rows = conn.execute("SELECT * FROM sessions WHERE invitation_hash=? OR invitation_hash LIKE 'open:%' ORDER BY created_at", (invitation_hash(),)).fetchall()
            result = dict(exported_at=now(), total_questions=TOTAL, sessions=[snapshot(row, conn) for row in rows])
        response = jsonify(result)
        if request.path.endswith('/export'):
            response.headers['Content-Disposition'] = 'attachment; filename=respuestas.json'
        return response

    @app.delete('/api/admin/responses')
    @admin
    def erase_admin():
        # Eliminar también sesiones de invitaciones antiguas.
        with db() as conn:
            conn.execute('DELETE FROM sessions')
        return jsonify(deleted=True)

    @app.cli.command('invitation')
    def show_invitation():
        """Imprime el enlace privado; no lo publiques en repositorios."""
        if app.config['REQUIRE_INVITATION']:
            click.echo(app.config['BASE_URL'] + '/i/' + app.config['INVITATION_TOKEN'])
        else:
            click.echo(app.config['BASE_URL'] + '/')

    return app


if __name__ == '__main__':
    # No registrar IP, rutas de invitación, ni cabeceras en el servidor local.
    logging.getLogger('werkzeug').disabled = True
    create_app().run(host='127.0.0.1', port=int(os.getenv('PORT', '5000')), debug=False)
