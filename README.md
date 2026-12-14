# Kuro-Bot

> **English summary:** a Spanish-language Telegram bot with its own character (Kuro, a palico)
> that lets a small private group request anime for a shared home library. It was built for
> one very specific setup and works together with
> [Anime-Automator](https://github.com/miguerubsk/Anime-Automator). It is published as a work
> sample, not as a ready-to-use tool: the bot itself is private and no support is provided.

Kuro es un bot de Telegram con el que un grupo pequeño de personas pide animes para una
biblioteca compartida. Busca en las fuentes configuradas, enseña las fichas con portada y
sinopsis y manda los encargos a [Anime-Automator](https://github.com/miguerubsk/Anime-Automator),
que los descarga y los organiza. Tiene personalidad propia: Kuro es un felyne que trata
con su «miauestro» (el administrador) y con los clientes.

## Para qué es (y para qué no)

Está hecho para un caso muy concreto: un grupo privado, unas fuentes y una biblioteca
determinadas, todo en español. Lo publico **como muestra de trabajo**, para enseñar cómo está
diseñado y probado. **No es una herramienta lista para usar.** El bot es privado (solo atiende
a una lista de acceso), así que no incluye instrucciones de instalación y no acepto issues ni
pull requests.

## Qué puede tener interés

- **Patrón orden (*command*):** cada comando, mensaje o botón es una clase que se registra sola.
  Para añadir uno no hay que tocar nada más (abierto-cerrado), y el control de acceso está
  centralizado.
- **Flujo de encargos:**
  - cupos semanales por cliente («carros»);
  - aprobación del administrador;
  - «todas las temporadas» como un solo encargo, con sus OVAs, especiales y películas, agrupados
    con AniList;
  - avisos de progreso capítulo a capítulo.
- **Seguimiento semanal de lo que está en emisión:**
  - ventanas de comprobación calculadas con el horario de emisión de AniList;
  - coordinado con change-detection.io y con Anime-Automator;
  - fin automático cuando la serie termina.
- **Fiabilidad:**
  - estado en SQLite;
  - bandeja de salida, para que ningún aviso se pierda aunque se caiga Telegram;
  - eventos de Anime-Automator con secreto compartido;
  - si un apagón deja un encargo a medias, se detecta al arrancar y se avisa al administrador;
  - sigue funcionando durante los bloqueos de IP de LaLiga (`bot/services/netblock.py`): busca
    otra IP por DNS cifrado sin desactivar la verificación TLS, o sale por un proxy si no hay
    ninguna libre. El porqué está en el
    [README de Anime-Automator](https://github.com/miguerubsk/Anime-Automator#los-bloqueos-de-laliga).
- **Un personaje con pruebas:**
  - más de 700 frases con variantes, niveles de confianza y su propia historia;
  - pruebas que comprueban que cada frase usa solo los datos que recibe, que el HTML está bien
    formado y que no se repiten.
- **Pruebas:** unas 350 pruebas automatizadas, con dobles de Telegram, de Anime-Automator y de
  la web.

## Estructura

```
bot/
  core/        modelos, almacenamiento (SQLite), cupos, control de acceso
  handlers/    comandos y botones (patrón orden)
  orders/      encargos: búsqueda, selección, aprobación, envío
  tracking/    seguimiento semanal y sus ventanas
  events/      eventos que llegan de Anime-Automator
  services/    la web de fichas, AniList, Anime-Automator, change-detection
  messaging/   envío con bandeja de salida
  persona/     el personaje: frases, niveles de confianza y su ficha
  ui/          textos, teclados y fichas
tests/         pruebas
```

## Tecnologías

Python 3.12 · python-telegram-bot (asyncio) · httpx · SQLite · BeautifulSoup · AniList (GraphQL) ·
Docker

## Licencia

[MIT](LICENSE).
