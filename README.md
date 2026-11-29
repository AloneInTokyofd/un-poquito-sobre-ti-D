# Un poquito más sobre ti ♡

Encuesta personal con 26 preguntas principales y dos preguntas condicionales, gatitos, colores y enlaces musicales opcionales. **La página y el guardado de respuestas funcionan completamente en Netlify**, usando Netlify Functions y Netlify Blobs. No hace falta Render, otro servidor ni `API_ORIGIN`.

HTML, CSS y JavaScript puro en la página. La API publicada usa JavaScript para ejecutarse en Netlify. `monitor.py` sigue usando Python, Rich y Requests desde tu Mac. Flask y SQLite quedan disponibles exclusivamente como alternativa para probar en local.

## Publicar desde GitHub en Netlify

El proyecto ya incluye `netlify.toml`:

- Build: `python3 build_static.py`
- Publish directory: `dist`
- Functions directory: `netlify/functions`
- Node: 24; Python para el build: 3.13.

Netlify instala `package.json` y `requirements.txt`. El build genera únicamente los archivos públicos; Netlify empaqueta además la función `api.mjs` fuera de `dist`.

En **Project configuration → Environment variables**, configura estas dos variables privadas con alcance **Functions** y contexto de producción:

| Variable | Uso |
| --- | --- |
| `SECRET_KEY` | Secreto aleatorio de al menos 32 caracteres para firmar cookies. |
| `ADMIN_TOKEN` | Otro secreto distinto de al menos 32 caracteres; protege el monitor y la exportación. |

Puedes usar los valores ya guardados en tu `.env` local. No los pongas en Git, `netlify.toml`, HTML ni JavaScript del navegador. No necesitas configurar `API_ORIGIN`, `DATABASE_PATH` ni `BASE_URL` en Netlify. El origen permitido se obtiene de la URL real de cada petición.

Después de guardar variables o cambiar código, despliega de nuevo. La función responde temporalmente con un error de configuración si faltan los secretos. No introduzcas datos personales hasta que funcione el guardado y el monitor.

El enlace normal del sitio abre la bienvenida y el botón Empezar. Cada navegador tiene su propia sesión; compartir el enlace no comparte respuestas. La web no verifica la identidad de quien responde.

## Monitor activo en tu Mac

Dentro de la carpeta del proyecto:

```sh
source .venv/bin/activate
python3 monitor.py
```

Configura en tu `.env`:

```dotenv
SERVER_URL=https://unpoquitosobreti.netlify.app
ADMIN_TOKEN=EL_MISMO_TOKEN_PRIVADO_CONFIGURADO_EN_NETLIFY
```

Usa el dominio definitivo de tu sitio si es diferente. Deja la terminal abierta y el Mac despierto y conectado a internet. El monitor consulta cada 30 segundos, muestra las respuestas, resalta nuevas en verde y modificadas en amarillo, y avisa mediante la campana de la terminal si está habilitada. También avisa cuando se finaliza una encuesta. La primera consulta carga lo existente sin sonar. Ctrl+C lo cierra.

Cada consulta correcta actualiza `respuestas.json` de forma atómica y con permisos privados. La primera confirmación y la última modificación se guardan por separado en fechas UTC. Una terminal amplia facilita leer las tablas. Si falla la conexión, conserva la última copia y reintenta.

Para exportar una vez:

```sh
python3 manage.py export
```

El formato sigue siendo `sessions[]`, con cada sesión y su objeto `responses` indexado por nombres descriptivos como `favorite_songs`, `favorite_colors` y `favorite_flowers`. Cada respuesta contiene pregunta, contenido, fechas y sesión. La primera pregunta combina películas y series bajo `favorite_movies_series`.

## Guardado y borrado

Solo **Guardar y seguir** confirma el contenido. Saltar y retroceder conservan lo confirmado y cambian la posición. No se registran borradores ni pulsaciones. Puedes terminar dejando preguntas en blanco.

Netlify Blobs conserva los datos entre despliegues del mismo sitio. Se usa consistencia fuerte y escrituras condicionales por versión para evitar perder respuestas si dos ventanas guardan al mismo tiempo. Las revisiones y ramas de despliegue usan almacenes separados de producción.

La cookie HttpOnly, Secure y SameSite recuerda la sesión durante hasta 90 días. Al cambiar de navegador o borrar cookies puede iniciarse otra sesión. Las respuestas se consultan con esa cookie o con el token administrativo; no hay un listado público.

Ella puede usar **Sobre tus respuestas → Borrar mis respuestas**. Para borrar administrativamente todas las respuestas del sitio:

```sh
python3 manage.py delete --confirm
```

El borrado administrativo vacía el contenido confirmado y revoca las sesiones. Queda un registro interno mínimo de revocación, sin respuestas, para impedir que una petición que estaba en vuelo vuelva a guardar lo eliminado. Las exportaciones y copias locales se borran por separado.

La antigua base SQLite en `data/` sigue intacta: los datos locales no se suben ni se migran automáticamente a Netlify. El monitor puede consultar el servidor local o el sitio remoto cambiando `SERVER_URL`.

## Pruebas locales

```sh
npm install
npm test
source .venv/bin/activate
python3 -m unittest discover -s tests -v
python3 build_static.py
```

Para probar la alternativa Flask/SQLite:

```sh
source .venv/bin/activate
python3 app.py
```

Abre `http://127.0.0.1:5000/`. Esto prueba el servidor local; para el monitor local usa `SERVER_URL=http://127.0.0.1:5000`. `.env.example` documenta estas variables opcionales. No hace falta cambiar las claves de tu entorno local para publicar.

## Actualizar el sitio

```sh
git add .
git commit -m "Actualizar encuesta"
git push origin main
```

El despliegue conectado a GitHub publica página y funciones juntas. No uses Netlify Drop subiendo solo `dist`: ese método no empaqueta la API y sus dependencias. El proyecto completo debe publicarse mediante el repositorio conectado o una herramienta que incluya Netlify Functions.

## Privacidad y comprobaciones

La aplicación no almacena IP, ubicación o datos del dispositivo; no usa analítica ni fuentes remotas. Valida tamaños, tipos, opciones y enlaces HTTPS de Spotify/YouTube. Las escrituras exigen cookie, CSRF y mismo origen. Respuestas de API sin caché, contenido de texto escapado y secretos exclusivamente en el servidor. Netlify puede mantener sus propios registros de infraestructura y aplica sus límites de uso y plan.

No subas `.env`, bases, exportaciones, `node_modules`, copias de seguridad ni tu entorno virtual a Git. Revisa el dominio de producción desde el teléfono antes de enviar el enlace. Las referencias de los gatitos están en `REFERENCIAS_VISUALES.md`.

Documentación oficial: [Netlify Functions](https://docs.netlify.com/build/functions/overview/) y [Netlify Blobs](https://docs.netlify.com/build/data-and-storage/netlify-blobs/). Resultados y límites de las pruebas en `VERIFICACION.md`.


## Encuesta actual de 26 preguntas

Los seguimientos de videojuegos y lectura se guardan bajo `answer.followup.favorite_video_games` y `answer.followup.favorite_book`. Al confirmar «No», el servidor elimina ese seguimiento de la respuesta actual. Las listas usan `answer.items`; las canciones pueden incluir además `answer.links`.

La edición actual es `survey_version: 2`. Las respuestas anteriores se conservan como `legacy_responses` en la exportación y no se reutilizan como respuestas a preguntas distintas. SQLite conserva la tabla anterior y usa `survey_answers` y `survey_progress` para la nueva edición; Netlify conserva el historial dentro de cada sesión al actualizarla. Solo un borrado explícito del participante o del administrador elimina ese historial.

El monitor mantiene `python3 monitor.py` y la consulta cada 30 segundos. Si el Python global no tiene las dependencias, utiliza automáticamente el entorno `.venv` existente, sin instalar paquetes. Muestra los seguimientos debajo de su pregunta principal, los estados de respuesta y la cuenta de omitidas. Los borradores no se envían al servidor.

Pruebas locales: `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'` y `npm test`. `tests/browser-survey.cjs` usa Playwright contra un servidor de prueba local y rechaza orígenes remotos. La actualización de la web publicada requiere desplegar juntos el frontend, `questions.json` y la función de Netlify.


## Descargar respuestas sin dejar el monitor abierto

Cada confirmación se guarda en el servidor, no en el monitor. Cuando la encuesta y su función están publicadas en Netlify, Netlify Blobs almacena los registros JSON aunque el Mac esté bloqueado o apagado. En modo local, SQLite necesita que el servidor del Mac siga funcionando.

Para obtener la copia local, abre `Descargar respuestas.command` con doble clic. Utiliza la configuración privada de `.env` y el exportador autenticado existente, sin poner tokens en la URL. Guarda `respuestas.json` en el proyecto (o en `EXPORT_PATH` si se configuró). No deja el monitor ejecutándose. Los errores de conexión o las exportaciones mal formadas conservan la copia anterior. Antes de reemplazar una descarga válida, guarda además la copia previa en `.codex-backups/exports/`, con permisos privados y fuera de Git. El archivo mantiene permisos privados 0600 y sigue excluido de Git.

Una Mac dormida o apagada no puede actualizar un archivo local: la descarga se realiza cuando está despierta y conectada. No se crea ningún JSON público con las respuestas en la web.
