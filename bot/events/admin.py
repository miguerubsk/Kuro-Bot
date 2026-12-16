"""
Avisos de Anime-Automator para el miauestro (job_id «admin»).

Todo lo que antes llegaba por el Telegram de Anime-Automator (capítulos
guardados, reintentos, carpetas nuevas, reorganizaciones, copias sustituidas,
la NAS caída...) llega ahora aquí: cada aviso trae su tipo («event»), sus
datos y el texto de siempre («text»). Kuro lo cuenta con la frase
«auto_<event>» si la tiene; si no, o si le faltan datos, lo reenvía tal cual
(«auto_notice»), así que un aviso nuevo de Anime-Automator nunca se pierde.
"""

import logging

from ..persona import lines as L

log = logging.getLogger(__name__)

ADMIN_JOB = "admin"
RESERVED = {"job_id", "event", "text"}
EPISODE_EVENTS = {"episode_done", "episode_failed"}


class AdminNotices:
    async def handle(self, k, raw: dict):
        text = self.render(k, raw)
        if text:
            await k.messenger.send(k.admin, text)
        log.info("Aviso de Anime-Automator para el miauestro: %s", raw.get("event"))

    def render(self, k, raw: dict) -> str:
        event = str(raw.get("event") or "")
        fallback = str(raw.get("text") or "")
        values = {key: v for key, v in raw.items()
                  if key not in RESERVED and isinstance(v, (str, int, float)) and not isinstance(v, bool)}
        values["text_html"] = fallback
        key = self._key(event, raw)
        try:
            text = k.persona.say(key, k.admin, **values)
        except (KeyError, IndexError, ValueError):
            log.warning("Faltan datos para la frase %s; reenvío el texto de Anime-Automator", key)
            return fallback or event
        return text + self._suffix(k, event, raw)

    @staticmethod
    def _key(event: str, raw: dict) -> str:
        key = f"auto_{event}"
        if raw.get("movie") and f"{key}_movie" in L.LINES:
            key += "_movie"
        if event == "library_check_done" and not raw.get("bad"):
            key = "auto_library_check_clean"
        return key if key in L.LINES else "auto_notice"

    @staticmethod
    def _suffix(k, event: str, raw: dict) -> str:
        """Lo que va detrás de los avisos de capítulos: si vino por la ruta alternativa y el resumen del lote."""
        if event not in EPISODE_EVENTS:
            return ""
        extra = ""
        if event == "episode_done" and raw.get("source") == "nyaa":
            extra += "\n" + k.persona.say("auto_alt_source", k.admin)
        return extra + str(raw.get("progress_html") or "")
