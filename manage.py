"""Enlace privado, exportación y borrado administrativo desde .env."""
import argparse
import uuid
from datetime import datetime, timezone
import os
from pathlib import Path
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv
from monitor import atomic_export

ROOT = Path(__file__).resolve().parent

def backup_export(path):
    """Keep the previous private download before replacing it with a fresh one."""
    if not path.exists():
        return None
    folder = path.parent / '.codex-backups' / 'exports'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(folder, 0o700)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    backup = folder / f'respuestas-{stamp}-{uuid.uuid4().hex[:8]}.json'
    try:
        with path.open('rb') as source, os.fdopen(os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as target:
            while chunk := source.read(65536):
                target.write(chunk)
    except OSError:
        backup.unlink(missing_ok=True)
        raise
    return backup


def validate_export(data):
    """Reject an error/HTML-proxy JSON before replacing the private local copy."""
    if not isinstance(data, dict) or not isinstance(data.get('sessions'), list):
        raise ValueError('El servidor no devolvió una exportación válida. La copia anterior se conserva.')
    total = data.get('total_questions')
    if type(total) is not int or total < 1 or not isinstance(data.get('exported_at'), str):
        raise ValueError('La exportación está incompleta. La copia anterior se conserva.')
    for session in data['sessions']:
        if not isinstance(session, dict) or not isinstance(session.get('session_id'), str) or not isinstance(session.get('responses'), dict):
            raise ValueError('La exportación contiene una sesión incompleta. La copia anterior se conserva.')
        for field in ('responses', 'legacy_responses'):
            answers = session.get(field, {})
            if not isinstance(answers, dict) or any(not isinstance(a, dict) or not isinstance(a.get('answer'), dict) for a in answers.values()):
                raise ValueError('La exportación contiene respuestas incompletas. La copia anterior se conserva.')
    return data


def main():
    load_dotenv(ROOT / '.env')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['invitation', 'export', 'delete'])
    parser.add_argument('--confirm', action='store_true', help='Confirmar borrado irreversible del servidor')
    args = parser.parse_args()
    base = os.getenv('SERVER_URL', os.getenv('BASE_URL', 'http://127.0.0.1:5000')).rstrip('/')
    u = urlparse(base)
    if u.scheme not in ('http', 'https') or not u.hostname or u.username or u.password or u.path not in ('', '/') or u.query or u.fragment:
        parser.error('Configura SERVER_URL sin rutas ni credenciales.')
    if u.scheme != 'https' and u.hostname not in ('127.0.0.1','localhost','::1'):
        parser.error('Usa HTTPS para el servidor remoto.')
    if args.action == 'invitation':
        public_url = os.getenv('BASE_URL', base).rstrip('/')
        if os.getenv('REQUIRE_INVITATION', 'false').lower() != 'true':
            print(public_url + '/')
            return
        token = os.getenv('INVITATION_TOKEN', '')
        if len(token) < 32: parser.error('Configura INVITATION_TOKEN en .env.')
        print(public_url + '/i/' + token)
        return
    token = os.getenv('ADMIN_TOKEN', '')
    if len(token) < 32: parser.error('Configura ADMIN_TOKEN en .env.')
    if args.action == 'delete' and not args.confirm:
        parser.error('Para borrar todas las respuestas del servidor, añade --confirm. Exporta antes si necesitas una copia.')
    try:
        response = requests.request('GET' if args.action == 'export' else 'DELETE',
            base + ('/api/admin/export' if args.action == 'export' else '/api/admin/responses'),
            headers={'Authorization': 'Bearer ' + token}, timeout=(5, 15), allow_redirects=False)
        if response.status_code != 200:
            raise ValueError(f'El servidor devolvió HTTP {response.status_code}. Revisa URL y ADMIN_TOKEN.')
        if args.action == 'export':
            path = Path(os.getenv('EXPORT_PATH', str(ROOT / 'respuestas.json')))
            data = validate_export(response.json())
            backup = backup_export(path)
            atomic_export(data, path)
            print(f'Exportación guardada en {path}. Contiene respuestas privadas.')
            if backup:
                print(f'Copia anterior conservada en {backup}.')
        else:
            print('Respuestas y sesiones borradas del servidor. Elimina también cualquier copia JSON que ya no necesites.')
    except (requests.RequestException, ValueError, OSError) as exc:
        # No imprimir excepciones de Requests: podrían contener datos de conexión.
        raise SystemExit(str(exc) if isinstance(exc, ValueError) else 'No se pudo completar la operación. Revisa conexión y permisos locales.')

if __name__ == '__main__': main()
