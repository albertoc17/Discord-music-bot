# Arturo: asistente personal para Discord

**Arturo** es un asistente personal para un servidor privado de Discord. En esta
primera etapa reproduce musica desde una busqueda, una URL o una playlist,
mantiene una cola por servidor y se controla con comandos slash.
Responde con distintas frases chilenas mientras busca, agrega y reproduce temas.

## Requisitos

- Python 3.11 o posterior.
- [FFmpeg](https://ffmpeg.org/download.html) instalado y disponible como `ffmpeg` en el `PATH`.
- Para compatibilidad completa con YouTube, un runtime de JavaScript compatible con `yt-dlp`, como [Deno](https://docs.deno.com/runtime/getting_started/installation/) (recomendado por el proyecto) o Node.js.
- Una aplicacion/bot creada en el [Discord Developer Portal](https://discord.com/developers/applications).

## Preparacion

1. Abre el [Discord Developer Portal](https://discord.com/developers/applications),
   pulsa **New Application**, escribe `Arturo` y crea la aplicacion.
2. En **Bot**, pulsa **Reset Token**, copia el token y guardalo en `DISCORD_TOKEN`
   dentro de `.env`. El token funciona como una contrasena: no lo pegues en el
   chat ni lo subas a Git.
3. En **Installation**, habilita **Guild Install** y selecciona
   **Discord Provided Link**.
4. En **Default Install Settings > Guild Install**, agrega los scopes `bot` y
   `applications.commands`.
5. Concede solamente **View Channels**, **Send Messages**, **Connect**, **Speak**
   y **Set Voice Channel Status**. Copia el enlace de instalacion, abrelo y
   elige tu servidor. Para usar la limpieza de mensajes, revisa también los
   permisos indicados en [Administración](#administración).
6. En Discord, activa **Ajustes de usuario > Avanzado > Modo desarrollador**.
   Haz clic derecho sobre tu servidor, selecciona **Copiar ID del servidor** y
   guardalo en `DISCORD_GUILD_ID` dentro de `.env`.
7. Instala el proyecto en un entorno virtual:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

8. Si todavia no existe `.env`, copia el ejemplo. Pega el token y el ID del
   servidor; este ultimo hace que los comandos aparezcan inmediatamente durante
   el desarrollo.

```powershell
Copy-Item .env.example .env
```

Nunca publiques el archivo `.env` ni el token del bot.

El despliegue de GitHub Actions usa `DISCORD_GUILD_ID` de las variables del
repositorio o del entorno `production`, con `776554750333550662` como valor
predeterminado. Antes de reiniciar el servicio, actualiza esa clave en el `.env`
del servidor conservando el token y las demás opciones. El bot sincroniza los
comandos con ese servidor al arrancar; no hace falta volver a invitarlo.

## Ejecutar

```powershell
python -m personal_music_bot
```

Tambien queda instalado el comando `discord-music-bot`.

## Comandos

### Deportes
- `/partido [equipo] [temporada]`: muestra resultados recientes del equipo en la Liga de Primera de Chile.
- `/tabla [temporada]`: tabla de posiciones, partidos jugados, diferencia de goles y puntos.
- `/goleadores [temporada]`: máximos goleadores de la liga chilena.
- `/calendario [temporada]`: próximos cinco partidos de la Liga de Primera.
- `/equipo [nombre] [temporada]`: ficha y balance de temporada; incluye los próximos partidos con fecha, hora chilena y estadio cuando ESPN los publica.
- `/jugador [nombre]`: ficha resumida con equipo, posición, edad, nacionalidad, dorsal y estadísticas de temporada disponibles.

  Los datos usan los endpoints públicos JSON de ESPN para `chi.1` (Primera División de Chile); no requieren API key. ESPN no publica documentación oficial para estos endpoints, así que su disponibilidad o formato puede cambiar.

Los comandos deportivos se pueden usar desde cualquier canal de texto.

- `/cuantomemide`: mide en broma a quien lo ejecuta, con un número aleatorio
  entre 1 y 47 cm y una talla según el resultado. Cada uso hace un nuevo sorteo.

`/cuantomemide` se puede usar en cualquier canal de texto del servidor.
Los comandos y botones de música de Arturo funcionan en el canal de texto
llamado exactamente `musica`. En otros canales responde con una puteada chilena
al azar indicando que uses `#musica`, sin ejecutar la acción. Los hilos y los
mensajes privados tampoco están habilitados.

### Administración

`/admin limpiar` revisa un canal de texto y muestra una vista previa privada con
el número de coincidencias y enlaces a hasta cinco mensajes. Para borrar la
selección, pulsa **Confirmar borrado** dentro de 60 segundos. Los mensajes
fijados y los mensajes de sistema se conservan.

Durante el borrado, Arturo indica cuántos mensajes se han procesado. Discord
permite borrar en bloque los mensajes recientes. Los mensajes de más de 14 días
se borran uno por uno y pueden tardar más.

- `texto` busca una frase literal sin distinguir mayúsculas.
- `autor` selecciona a quien escribió el mensaje.
- `referencia_autor` acepta el enlace a un mensaje del autor en el canal elegido
  o su ID de usuario. Funciona aunque el autor ya no esté en el servidor.
- `bots` y `adjuntos` permiten elegir **Sí** o **No**.
- `canal` permite elegir otro canal de texto. Por defecto se usa el actual.
- `revisar` define cuántos mensajes recientes buscar, entre 1 y 1000 (100 por defecto).
- `maximo` limita el borrado a entre 1 y 100 coincidencias (100 por defecto).

Indica al menos un filtro. Si combinas varios, el mensaje debe cumplirlos todos.
Por ejemplo, `/admin limpiar texto:spoiler bots:No revisar:300`. Usa `autor` o
`referencia_autor` para filtrar por autor.

Arturo y quien ejecuta el comando necesitan **Ver canal**, **Leer historial de
mensajes** y **Gestionar mensajes** en el canal elegido. Para `texto` o `adjuntos`,
activa **Message Content Intent** en la sección **Bot** del [Discord Developer
Portal](https://discord.com/developers/applications).

### Música
- `/play [búsqueda]`: busca o agrega una canción, URL o playlist a la cola.
- `/radio [emisora]`: elige entre 10 radios chilenas (incluye Radio Futuro, enfocada en rock); reemplaza la reproducción y la cola actual.
- `/pause`: pausa la música actual.
- `/resume`: continúa la música pausada.
- `/skip`: salta a la siguiente canción.
- `/stop`: detiene la música y vacía la cola.
- `/queue`: muestra la canción actual y hasta 10 próximas.
- `/nowplaying`: muestra los detalles de la canción actual.
- `/stats`: muestra las canciones más escuchadas y quiénes más pidieron durante el mes.
- `/leave`: desconecta el bot del canal de voz.

### Configuración
- `/volume [nivel]`: ajusta el volumen de 0 a 100 (defecto: 70%).
- `/quality [bitrate]`: cambia la calidad de audio (64k, 96k, 128k, 192k, 256k).
- `/ping`: muestra la latencia del bot.
- `/status`: muestra la version desplegada y el consumo de CPU y memoria del bot.
- `/restart`: reinicia el proceso del bot; solo pueden usarlo los administradores.
- `/help`: lista todos los comandos disponibles.

Al conectarse con `/play`, Arturo publica un panel que se mantiene al final del chat con:
- Título y enlace de la canción actual
- **Barra de progreso** que se actualiza en tiempo real (se muestra cada 1 segundo)
- Duración actual / total
- Quién pidió la canción
- Número de canciones en cola
- Miniatura de la portada

Los botones permiten reproducir/pausar (⏯️), detener (⏹️) y pasar a la siguiente canción (⏭️).
Solo los usuarios en el mismo canal de voz pueden usarlos.

Mientras reproduce, el estado del canal de voz muestra el nombre de la canción actual. Si
queda inactivo, el bot se despide y se desconecta solo después de cinco minutos. Este
tiempo, el volumen, el bitrate de audio, el límite de una playlist y la ruta a FFmpeg se
pueden cambiar en `.env`; revisa `.env.example`.

Al salir del canal, Arturo elimina su panel para que la despedida sea su último mensaje.
Las estadísticas se guardan en SQLite al comenzar cada reproducción y sobreviven a los
reinicios. La base se crea automáticamente en `data/arturo_stats.sqlite3` cuando el bot
arranca. Si hace falta cambiarla, se puede definir `STATS_DATABASE_PATH` en el `.env` real.

En cada canción hay un 5% de probabilidad de que Arturo putee, en un momento aleatorio,
a una persona del canal de voz. El nombre se muestra como texto y no genera una mención.

## Calidad

```powershell
ruff check .
pytest
```

## Nota sobre las fuentes de audio

`yt-dlp` resuelve las fuentes en tiempo de reproduccion y debe mantenerse actualizado cuando un proveedor cambia su sitio:

```powershell
python -m pip install --upgrade "yt-dlp[default]"
```

Si YouTube responde `Sign in to confirm you're not a bot`, se puede configurar un
archivo de cookies en formato Netscape sin subirlo al repositorio. Copia el archivo
al servidor en una ruta protegida, limita sus permisos al usuario del servicio y
define `YOUTUBE_COOKIES_FILE` en el `.env`, por ejemplo:

```dotenv
YOUTUBE_COOKIES_FILE=/etc/discord-music-bot/youtube-cookies.txt
```

El archivo contiene credenciales de sesión: no lo compartas ni lo guardes en Git.
Usar cookies de una cuenta de YouTube puede exponer esa cuenta a restricciones o
suspensión; considera una cuenta dedicada y revisa la guía oficial de
[yt-dlp sobre cookies](https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp).
Reinicia el servicio después de cambiar el `.env`.

Usa el bot respetando las condiciones del servicio de cada fuente y solo con contenido que tengas derecho a reproducir.
