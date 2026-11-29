# Un poquito más sobre ti ♡

Encuesta personal con 20 preguntas exactas, gatitos, colores personalizados y enlaces musicales opcionales. **El enlace abre directamente la bienvenida y el botón «Empezar». No exige invitación.** Cada navegador tiene su propia sesión; abrir el mismo enlace desde otro navegador no muestra las respuestas de la otra persona.

## Probar en tu Mac

Dentro de esta carpeta:

```sh
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -r requirements.txt
python3 setup_local.py
python3 app.py
```

Abre **http://127.0.0.1:5000/**. Si ya tenías `.env`, consérvalo: no hace falta regenerar sus claves. Asegúrate de tener `REQUIRE_INVITATION=false` o elimina esa variable, cuyo valor predeterminado es `false`.

Si el puerto está ocupado, cambia `PORT`, `BASE_URL` y `SERVER_URL` a un puerto libre. `setup_local.py` no sobrescribe `.env` y genera tres claves distintas con permisos privados.

## Publicarla en Netlify y enviarle el enlace

Netlify sirve la página HTML/CSS/JS. **El servidor Flask y SQLite se alojan aparte**, por ejemplo en Render con un disco persistente. Subir los archivos Python directamente a Netlify no ejecuta Flask ni guarda respuestas.

La configuración incluida utiliza [el proxy de Netlify](https://docs.netlify.com/manage/routing/redirects/rewrites-proxies/): el navegador llama a `/api/...` en el mismo sitio y Netlify envía esa petición a Flask. No hay tokens administrativos dentro de los archivos publicados.

### 1. Publicar Flask

Usa un repositorio privado con el contenido de esta carpeta y el Blueprint `render.yaml`, o configura un servicio Python con:

```sh
pip install -r requirements.txt
```

Comando de arranque:

```sh
gunicorn 'app:create_app()' --bind 0.0.0.0:$PORT --workers 1 --error-logfile -
```

Variables del servidor:

| Variable | Valor en producción |
| --- | --- |
| `SECRET_KEY` | Secreto aleatorio de al menos 32 caracteres. |
| `ADMIN_TOKEN` | Otro secreto de al menos 32 caracteres, solo para ti. |
| `REQUIRE_INVITATION` | `false` |
| `COOKIE_SECURE` | `true` |
| `DATABASE_PATH` | `/var/data/respuestas.sqlite3`, con disco montado en `/var/data`. |
| `BASE_URL` | El origen de **Netlify** que ella abrirá, por ejemplo `https://tu-pagina.netlify.app`, sin barra final. |

El Blueprint genera los secretos y configura el disco. Actualiza `BASE_URL` cuando conozcas el dominio definitivo de Netlify. Flask debe validar el origen de la página pública, aunque esté alojado en otro dominio.

Render gratuito no conserva SQLite: usa un servicio con disco persistente o un VPS con almacenamiento persistente. [Documentación de Render sobre discos](https://render.com/docs/disks). No se ha contratado ni desplegado ningún servicio en esta entrega.

### 2. Publicar la página en Netlify desde Git

1. Importa el repositorio en Netlify. Si el proyecto está dentro de una subcarpeta de tu repositorio, selecciónala como **Base directory**; si subes el contenido de esta carpeta a la raíz, déjala vacía.
2. Configura la variable de build `API_ORIGIN=https://tu-backend.onrender.com`, usando el dominio real de Flask y sin `/api` ni barra final. Esta URL es pública; no es una credencial.
3. `netlify.toml` ya define el build **`python3 build_static.py`** y la carpeta a publicar **`dist`**. Netlify instala las dependencias de `requirements.txt` durante el build.
4. Publica. Actualiza `BASE_URL` en Flask con el origen exacto del sitio de Netlify y reinicia el backend.
5. Abre la dirección de Netlify: debe aparecer la bienvenida. Confirma una respuesta de prueba y comprueba que aparezca en tu monitor antes de enviar el enlace.
6. Envíale personalmente ese enlace normal, por ejemplo `https://tu-pagina.netlify.app/`. No necesita un código ni una ruta de invitación.

El build falla con una explicación si falta `API_ORIGIN`; evita publicar una configuración incompleta por accidente. No subas `.env`, `data/`, `respuestas.json` ni tu entorno virtual al repositorio.

### Alternativa: arrastrar una carpeta a Netlify Drop

Primero publica Flask como en el paso anterior. Después genera la página desde Terminal, dentro del proyecto y con el entorno virtual activo:

```sh
python3 build_static.py --api-origin https://tu-backend.onrender.com
```

Arrastra **solo la carpeta `dist` generada** a Netlify Drop. No arrastres todo el proyecto Python. Después configura `BASE_URL` en Flask con el origen que Netlify te asigne. `dist` incluye `_redirects`, `_headers`, la página y sus imágenes; no incluye credenciales ni la base de datos.

Cada vez que cambies el diseño o el dominio del backend, vuelve a generar `dist` y a subirla. Las respuestas se conservan en el disco del backend, no dentro de los archivos de Netlify.

## Monitor y exportación en tu Mac

En tu `.env` local configura:

```dotenv
SERVER_URL=https://tu-backend.onrender.com
ADMIN_TOKEN=el_token_administrativo_del_backend
```

`SERVER_URL` apunta directamente a Flask. No necesita el dominio de Netlify; las rutas administrativas están excluidas del proxy público.

```sh
source .venv/bin/activate
python3 monitor.py
```

El monitor emite un aviso sonoro de terminal cuando detecta respuestas nuevas, modificadas o la finalización de la encuesta, y mantiene el último aviso con su hora en la cabecera. La primera consulta carga las respuestas existentes sin emitir un aviso. El sonido depende de que tu terminal tenga habilitada la campana sonora; no es una notificación de macOS.

El monitor consulta cada 30 segundos, actualiza una sola pantalla con Rich y guarda `respuestas.json` tras cada consulta correcta. Muestra conexión, recorrido, respondidas, pendientes, cada pregunta, finalización y fecha de actualización. La detección puede tardar hasta 30 segundos, además del tiempo de conexión. Verde indica una respuesta nueva; amarillo una modificación. Si se pierde la conexión reintenta; Ctrl+C lo cierra. La primera consulta marca en verde lo que ya exista.

Para exportar sin dejar el monitor abierto:

```sh
python3 manage.py export
```

El archivo usa el formato `sessions[]`, con cada sesión y su objeto `responses`, indexado por nombres como `favorite_songs`, `favorite_colors` y `favorite_flowers`. Cada registro contiene `question_id`, `question`, `answer`, `confirmed_at`, `updated_at` y `session_id`. La primera pregunta combina películas y series bajo `favorite_movies_and_series`. Fechas ISO 8601 en UTC. `answer` tiene texto y, cuando corresponda, listas `colors`, `choices` o `links`.

El monitor incluye las sesiones de cada navegador: tu prueba y su encuesta son independientes. No se comprueba la identidad de quien responde. Puedes reconocer cada sesión por su identificador y sus respuestas.

## Cómo se guardan las respuestas

- **Guardar y seguir** confirma la respuesta actual. Saltar y retroceder solo cambian la posición y conservan la última respuesta confirmada.
- No se envían pulsaciones ni borradores. Al recargar, se recupera lo confirmado y la posición.
- La cookie privada del navegador conserva la sesión durante hasta 90 días. Cambiar de navegador, borrar cookies o usar incógnito puede crear otra sesión. Compartir el enlace normal no comparte las respuestas.
- La clave primaria de SQLite y un UPSERT impiden duplicados al modificar. La fecha de primera confirmación se conserva; reconfirmar el mismo contenido no cambia su fecha de modificación.
- Todas las preguntas son opcionales. Una respuesta confirmada en blanco aparece en el JSON pero no cuenta como respondida. Se puede terminar con preguntas pendientes.

## Borrar respuestas

Ella puede usar **Sobre tus respuestas → Borrar mis respuestas** para borrar su sesión de respuestas y comenzar de nuevo. Tú puedes borrar todas las sesiones desde Terminal:

```sh
python3 manage.py delete --confirm
```

Las exportaciones y copias anteriores deben eliminarse por separado. Detén el monitor antes de borrar sus archivos locales.

## Privacidad

La página se abre sin bloqueo. El enlace no verifica quién es la persona; cualquier visitante puede empezar su propia encuesta, pero no consultar las respuestas de otros visitantes. Estas se consultan desde su cookie de sesión o con el token administrativo. Comparte el enlace de forma personal si ese es el público que deseas.

El servidor mantiene cookies HttpOnly/SameSite, protección CSRF, validación de origen, límites de tamaño, validación de opciones y enlaces, cabeceras de seguridad y respuestas `no-store`. En producción, usa HTTPS y `COOKIE_SECURE=true`. Netlify no publica los archivos Python ni la base; `build_static.py` solo copia HTML y assets.

La aplicación no guarda IP, ubicación o características del dispositivo; no usa analítica, fuentes remotas ni `localStorage`. Los proveedores pueden mantener logs de infraestructura que la app no controla. El token administrativo se usa solo en la cabecera Authorization del monitor, nunca en el frontend. SQLite no incorpora cifrado propio; limita el acceso al disco y a tus copias.

El modo antiguo de invitación se conserva opcionalmente para uso directo con Flask poniendo `REQUIRE_INVITATION=true` y un `INVITATION_TOKEN` aleatorio. La configuración de Netlify de esta entrega usa acceso directo y requiere `REQUIRE_INVITATION=false`.

## Pruebas y archivos

```sh
python3 -m unittest discover -s tests -v
node --check static/js/survey.js
```

Se mantienen las pruebas de guardado, cambios, recuperación, exportación, borrado, monitor y autenticación, y se añaden pruebas de entrada directa, separación entre visitantes y generación de la carpeta pública sin secretos. Consulta `VERIFICACION.md` para resultados y límites.

`app.py` ejecuta Flask; `monitor.py` muestra respuestas; `manage.py` exporta y borra; `setup_local.py` configura el entorno local; `build_static.py` genera `dist`; `netlify.toml` configura Netlify; `render.yaml` prepara el backend persistente. Las preguntas están en `questions.json`; HTML en `templates`; diseño e imágenes en `static`. Los gatitos y sus referencias figuran en `REFERENCIAS_VISUALES.md`.

Antes de enviar el enlace, prueba desde un teléfono físico con datos móviles: apertura, confirmación, recarga y llegada al monitor. Esa verificación remota requiere tus servicios ya publicados.
