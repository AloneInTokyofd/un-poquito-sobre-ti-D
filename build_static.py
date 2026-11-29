"""Genera únicamente la página y assets públicos para Netlify."""
import argparse
import os
import shutil
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv
from jinja2 import Environment, FileSystemLoader, select_autoescape

ROOT = Path(__file__).resolve().parent


def build(origin=None, output=None):
    if origin is not None:
        origin = origin.rstrip('/')
        parsed = urlparse(origin)
        if (parsed.scheme != 'https' or not parsed.hostname or parsed.username or
                parsed.password or parsed.path or parsed.query or parsed.fragment or
                any(char.isspace() for char in origin)):
            raise ValueError('El backend externo opcional debe ser un origen HTTPS sin rutas.')
    output = Path(output) if output else ROOT / 'dist'
    # Regenerar desde cero impide publicar archivos antiguos por accidente.
    if output.resolve() in (ROOT.resolve(), ROOT.parent.resolve(), Path('/')):
        raise ValueError('La salida debe ser una carpeta de build independiente.')
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True, exist_ok=True)
    static = output / 'static'
    shutil.copytree(ROOT / 'static', static)
    env = Environment(loader=FileSystemLoader(ROOT / 'templates'), autoescape=select_autoescape(['html']))
    env.globals['url_for'] = lambda endpoint, filename: '/static/' + filename
    (output / 'index.html').write_text(env.get_template('index.html').render(), encoding='utf-8')
    (output / '404.html').write_text(env.get_template('unavailable.html').render(), encoding='utf-8')
    # En Netlify las rutas /api/* las resuelve la función nativa api.mjs.
    # El parámetro origin conserva compatibilidad con el modo externo opcional.
    if origin is not None:
        (output / '_redirects').write_text(
            '/api/admin/* /404.html 404!\n'
            f'/api/* {origin}/api/:splat 200!\n', encoding='utf-8')
    # Las respuestas dinámicas devuelven además no-store desde Flask.
    (output / '_headers').write_text('''/*
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
  Referrer-Policy: no-referrer
  Permissions-Policy: geolocation=(), camera=(), microphone=()
  Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'
  Strict-Transport-Security: max-age=31536000
''', encoding='utf-8')
    (output / 'robots.txt').write_text('User-agent: *\nDisallow: /\n', encoding='utf-8')
    return output


def main():
    load_dotenv(ROOT / '.env')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api-origin', default=None)
    args = parser.parse_args()
    try:
        output = build(args.api_origin)
    except ValueError as error:
        parser.error(str(error))
    print(f'Página generada en {output}. El despliegue de Netlify incluye también netlify/functions y package.json desde el repositorio.')


if __name__ == '__main__':
    main()
