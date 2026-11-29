# Verificación de la entrega

## Guardado, recuperación, exportación y autenticación

Se ejecutó `python3 -m unittest discover -s tests -v`: **8 pruebas correctas**, con SQLite temporal y credenciales ficticias. Cubren guardado, modificación conservando primera confirmación, ausencia de duplicados, reenvío idempotente, recuperación desde una nueva instancia de Flask, exportación JSON, eliminación propia y administrativa, permisos de archivo y preservación del JSON anterior ante un error de escritura.

Se comprobaron tokens ausentes/incorrectos, sesión ausente, invitación inválida/revocada, CSRF, origen ajeno, ausencia del token administrativo en HTML/JS/estado, opciones inválidas, enlaces no permitidos o mal formados, límites y tipos de datos. También se confirmó el guardado de las 20 preguntas y tipos especiales y la finalización con preguntas omitidas.

## Monitor

Prueba simulada de desconexión y reconexión, exportación posterior y cierre con Ctrl+C: correcta. Se verificaron marcas de respuestas nuevas/modificadas y escritura atómica con permisos `0600`. La interfaz se construye con Rich, una vista Live y contador; el ciclo usa 30 segundos entre consultas y tiempos de espera acotados para Requests.

Además se consultó por HTTP el servidor de QA con Requests y el token administrativo, y se contrastaron las respuestas creadas desde el navegador: texto editado, tres colores, dos ambientes y un accesorio. Exportación local correcta. Todos esos datos son ficticios y están fuera de la entrega.

## Navegador y diseño móvil

Se recorrieron los 20 pasos en el navegador integrado, con anchos de **390 px** y **320 px**. `document.documentElement.scrollWidth` coincidió con el ancho de la ventana en ambos tamaños: sin desbordamiento horizontal en las pantallas comprobadas.

Se probaron inicio, guardado, retroceso, recuperación de la respuesta confirmada, edición, recarga conservando posición, saltos, rechazo de un enlace ajeno, aceptación de YouTube, colores sugeridos y personalizados, elección múltiple de ambientes, selección única de accesorios y pantalla final. La consola no mostró errores ni advertencias durante ese recorrido.

Las capturas se revisaron visualmente: gatitos visibles, campos y botones accesibles y texto ajustado al ancho móvil. Se respetan las preferencias de movimiento reducido. El CSS usa controles de al menos 44 px de alto para las acciones principales.

## Comprobación estática

`node --check static/js/survey.js`: correcto. Archivos Python compilados correctamente. La carpeta entregada y el ZIP no incluyen `.env`, SQLite, respuestas reales, entorno virtual ni archivos de caché.

## Límites pendientes de publicación

No se contrató ni se desplegó un servicio de Render. No se probó un teléfono físico, Safari móvil, una conexión desde datos celulares ni un dominio remoto con HTTPS. Haz esas comprobaciones después de publicar, antes de compartir la invitación. El proveedor puede mantener registros de infraestructura fuera del control de esta aplicación.

## Actualización de gatitos con imagen de referencia

Se reemplazaron las nueve ilustraciones SVG por poses con cuerpo compacto, contornos negros gruesos, rayitas grises y mejillas rosas. La portada usa la imagen proporcionada por el usuario; la pregunta de flores muestra el dibujo similar encontrado en internet, documentado en `REFERENCIAS_VISUALES.md`.

Se revisaron la bienvenida y las primeras siete pantallas en el navegador, incluyendo la carga y el recorte de la nueva imagen de flores. En 320 px no se observó desbordamiento horizontal. Se actualizó la captura de portada móvil. Las preguntas y el almacenamiento no cambiaron.

## Acceso directo y preparación para Netlify

La configuración predeterminada ahora permite abrir `/` sin invitación. Se ejecutaron **10 pruebas automáticas correctas**, incluidas las nuevas comprobaciones de sesiones independientes por navegador, protección administrativa, CSRF entre visitantes y generación de archivos públicos sin credenciales. `node --check static/js/survey.js` también pasó.

Se generó el build estático con un dominio ficticio de prueba fuera de la entrega. Se abrió localmente ese HTML con la API de Flask, sin pasar por `/i/`: bienvenida y botón Empezar visibles, guardado confirmado, posición recuperada tras recargar y respuesta anterior recuperada al retroceder. Comprobación móvil a 390 px y 320 px; sin desbordamiento horizontal en la pantalla medida a 320 px. Sin errores ni advertencias en la consola durante ese flujo.

La vista local combina los archivos estáticos y Flask para probar el flujo. **No sustituye una publicación real en Netlify**: siguen pendientes configurar el dominio del backend (`API_ORIGIN`), el origen público de Netlify (`BASE_URL`) y verificar cookies y peticiones a través del proxy de producción con HTTPS. No se ha publicado ningún sitio remoto.
