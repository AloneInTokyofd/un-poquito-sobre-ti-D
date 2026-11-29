"""Monitor privado. Ejecuta python3 monitor.py; Ctrl+C para salir."""
import json
import os
import tempfile
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
from rich.console import Console, Group
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

ROOT = Path(__file__).resolve().parent
QUESTIONS = json.loads((ROOT / 'questions.json').read_text(encoding='utf-8'))
POLL_SECONDS = 30


def atomic_export(data, path):
    """Copia íntegra o copia anterior; nunca un JSON a medio escribir."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf-8', delete=False) as f:
            temp = Path(f.name)
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write('\n')
        os.chmod(temp, 0o600)
        os.replace(temp, path)
    finally:
        if temp and temp.exists():
            temp.unlink()


def change_styles(previous, current):
    """Comparar contenido evita marcar cambios solo por fecha de exportación."""
    old = {(s['session_id'], key): value['answer'] for s in (previous or {}).get('sessions', []) for key, value in s['responses'].items()}
    styles = {}
    for s in current['sessions']:
        for key, value in s['responses'].items():
            identity = (s['session_id'], key)
            if identity not in old:
                styles[identity] = 'green'
            elif old[identity] != value['answer']:
                styles[identity] = 'yellow'
    return styles



def notification_summary(previous, current):
    """Avisar solo por cambios posteriores a la primera consulta exitosa."""
    if previous is None:
        return None
    changes = change_styles(previous, current)
    new = sum(style == 'green' for style in changes.values())
    modified = sum(style == 'yellow' for style in changes.values())
    completed_before = {s['session_id'] for s in previous.get('sessions', []) if s['completed']}
    finished = sum(s['completed'] and s['session_id'] not in completed_before for s in current['sessions'])
    parts = []
    if new:
        parts.append(f'{new} respuesta(s) nueva(s)')
    if modified:
        parts.append(f'{modified} respuesta(s) modificada(s)')
    if finished:
        parts.append('Encuesta finalizada ♡')
    return ' · '.join(parts) or None


def format_answer(answer):
    parts = [answer.get('text', '')]
    for field in ('choices', 'colors', 'links'):
        parts.extend(answer.get(field, []))
    return '\n'.join(x for x in parts if x) or 'Confirmada en blanco (opcional)'


def display(data, connected, status, countdown, updated, styles, last_notice=None):
    header = Text('Un poquito más sobre ti ♡\n', style='bold magenta')
    header.append('Conectado' if connected else 'Sin conexión · reintentando', style='green' if connected else 'yellow')
    header.append(f'  |  próxima consulta: {countdown:02d}s\n')
    header.append(f'Última consulta exitosa: {updated or "todavía ninguna"}\n', style='dim')
    header.append(status, style='dim')
    if last_notice:
        header.append('\nÚltimo aviso: ' + last_notice, style='bold green')
    panels = [Panel(header, border_style='magenta')]
    if not data or not data.get('sessions'):
        panels.append(Panel('Esperando a que alguien abra la encuesta ♡', border_style='dim'))
    for s in (data or {}).get('sessions', []):
        table = Table(expand=True, show_lines=True)
        table.add_column('Pregunta', ratio=2)
        table.add_column('Respuesta', ratio=3)
        table.add_column('Última modificación (UTC)', width=25)
        for q in QUESTIONS:
            a = s['responses'].get(q['key'])
            style = styles.get((s['session_id'], q['key']), '')
            table.add_row(Text(f"{q['id']}. {q['text']}"), Text(format_answer(a['answer']) if a else 'Sin respuesta', style=style), Text(a['updated_at'] if a else '—', style='dim'))
        visited = max(0, s['position'])
        summary = f"{'Finalizada ♡' if s['completed'] else 'En curso'} · recorrido {visited}/20 · {s['answered']} respondidas · {s['pending']} pendientes\nSesión {s['session_id']}"
        panels.extend([Panel(Text(summary), border_style='green' if s['completed'] else 'magenta'), table])
    panels.append(Text('Verde: nueva · Amarillo: modificada · Fechas en UTC · Ctrl+C para salir', style='dim'))
    return Group(*panels)


def main():
    load_dotenv(ROOT / '.env')
    console = Console()
    base = os.getenv('SERVER_URL', os.getenv('BASE_URL', 'http://127.0.0.1:5000')).rstrip('/')
    token = os.getenv('ADMIN_TOKEN', '')
    u = urlparse(base)
    if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password or u.path not in ('', '/') or u.query or u.fragment:
        console.print('Configura SERVER_URL como el origen del servidor, sin rutas ni credenciales.')
        return 1
    if u.scheme != 'https' and u.hostname not in ('localhost', '127.0.0.1', '::1'):
        console.print('Usa HTTPS para el servidor remoto.')
        return 1
    if len(token) < 32:
        console.print('Configura ADMIN_TOKEN en .env (al menos 32 caracteres).')
        return 1
    target = Path(os.getenv('EXPORT_PATH', str(ROOT / 'respuestas.json')))
    data, styles, updated = None, {}, None
    last_notice = None
    connected, status = False, 'Esperando la primera consulta.'
    due = time.monotonic()
    client = requests.Session()
    client.headers['Authorization'] = f'Bearer {token}'
    try:
        with Live(console=console, refresh_per_second=1, screen=True, vertical_overflow='visible') as live:
            while True:
                if time.monotonic() >= due:
                    live.update(display(data, connected, 'Consultando el servidor…', 0, updated, styles, last_notice), refresh=True)
                    try:
                        response = client.get(base + '/api/admin/responses', timeout=(5, 12), allow_redirects=False)
                        if response.status_code != 200:
                            raise requests.HTTPError(f'HTTP {response.status_code}')
                        incoming = response.json()
                        if not isinstance(incoming, dict) or not isinstance(incoming.get('sessions'), list):
                            raise ValueError('Formato inesperado')
                        next_styles = change_styles(data, incoming)
                        atomic_export(incoming, target)
                        notice = notification_summary(data, incoming)
                        if notice:
                            last_notice = datetime.now().astimezone().strftime('%H:%M:%S') + ' · ' + notice
                            console.bell()
                        styles, data = next_styles, incoming
                        updated = datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')
                        connected, status = True, 'respuestas.json actualizado · solo respuestas confirmadas.'
                    except requests.HTTPError as exc:
                        connected = False
                        status = 'Acceso rechazado: revisa ADMIN_TOKEN.' if '401' in str(exc) else 'El servidor devolvió un error. Reintento automático.'
                    except (requests.RequestException, ValueError, KeyError, TypeError):
                        connected, status = False, 'No se pudo consultar. Se conserva la última copia; reintento automático.'
                    except OSError:
                        connected, status = True, 'Servidor accesible, pero no se pudo escribir el JSON. Revisa EXPORT_PATH y permisos.'
                    due = time.monotonic() + POLL_SECONDS
                countdown = max(0, int(due - time.monotonic() + .999))
                live.update(display(data, connected, status, countdown, updated, styles, last_notice))
                time.sleep(.25)
    except KeyboardInterrupt:
        console.print('Monitor cerrado. Tu última exportación sigue guardada ♡')
    finally:
        client.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
