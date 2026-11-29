"""Crea configuración local sin imprimir credenciales. No sobrescribe .env."""
import os
import secrets
from pathlib import Path

root = Path(__file__).resolve().parent
target = root / '.env'
if target.exists():
    raise SystemExit('.env ya existe; edítalo para cambiar la configuración.')
values = {name: secrets.token_urlsafe(32) for name in ('SECRET_KEY', 'ADMIN_TOKEN', 'INVITATION_TOKEN')}
text = '\n'.join(f'{key}={value}' for key, value in values.items())
text += '\nDATABASE_PATH=data/respuestas.sqlite3\nBASE_URL=http://127.0.0.1:5000\nSERVER_URL=http://127.0.0.1:5000\nCOOKIE_SECURE=false\nREQUIRE_INVITATION=false\nPORT=5000\nEXPORT_PATH=respuestas.json\n'
fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, 'w') as f:
    f.write(text)
print('.env creado con tres claves distintas. No lo compartas ni lo subas a GitHub.')
