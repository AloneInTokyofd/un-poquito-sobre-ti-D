"""Question data and strict validation shared by the local server and monitor."""
import json
from pathlib import Path
from urllib.parse import urlparse

QUESTIONS = json.loads((Path(__file__).resolve().parent / 'questions.json').read_text(encoding='utf-8'))
TOTAL = len(QUESTIONS)
SURVEY_VERSION = 2


def clean_answer(q, value):
    if not isinstance(value, dict) or set(value) - {'text', 'links', 'choices', 'colors', 'items', 'followup'}:
        raise ValueError('Formato de respuesta no válido.')
    text = value.get('text', '')
    if not isinstance(text, str) or len(text) > 4000:
        raise ValueError('La respuesta debe tener como máximo 4000 caracteres.')
    result = {'text': text.strip()}
    for field, maximum, size in [('links', 5, 500), ('choices', 4, 80), ('colors', 3, 80), ('items', 20, 200)]:
        items = value.get(field, [])
        if not isinstance(items, list) or len(items) > maximum or any(not isinstance(x, str) or len(x) > size for x in items):
            raise ValueError(f'El campo {field} no es válido.')
        items = list(dict.fromkeys(x.strip() for x in items if x.strip()))
        allowed = {'links': q['kind'] == 'music', 'choices': q['kind'] in ('single', 'multi'),
                   'colors': q['kind'] == 'colors', 'items': q['kind'] in ('list', 'music')}
        if items and not allowed[field]:
            raise ValueError('Este campo no corresponde a la pregunta.')
        if field == 'links':
            for link in items:
                try:
                    u = urlparse(link)
                    valid = u.scheme == 'https' and not u.username and not u.password and u.hostname in (
                        'open.spotify.com', 'spotify.com', 'www.spotify.com', 'youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be', 'music.youtube.com')
                except ValueError:
                    valid = False
                if not valid:
                    raise ValueError('Usa enlaces HTTPS de Spotify o YouTube.')
        if field == 'choices' and (any(x not in q.get('options', []) for x in items) or (q['kind'] == 'single' and len(items) > 1)):
            raise ValueError('Elige una opción disponible.')
        if items:
            result[field] = items
    if 'followup' in value:
        extra = value['followup']
        if not isinstance(extra, dict) or not q.get('followup') or set(extra) - {q['followup']['key']}:
            raise ValueError('Pregunta adicional no válida.')
        if result.get('choices') == ['Sí'] and q['followup']['key'] in extra:
            result['followup'] = {q['followup']['key']: clean_answer(q['followup'], extra[q['followup']['key']])}
    # A confirmed No (or an empty choice) never keeps a previous follow-up.
    return result


def meaningful(answer):
    return any(answer.get(field) for field in ('text', 'links', 'choices', 'colors', 'items'))


def statistics(responses, visited):
    answered = sum(meaningful(responses.get(q['key'], {}).get('answer', {})) for q in QUESTIONS)
    omitted = sum(not meaningful(responses.get(q['key'], {}).get('answer', {})) for q in QUESTIONS[:visited])
    return dict(answered=answered, skipped=omitted, pending=TOTAL-answered-omitted, total=TOTAL)
