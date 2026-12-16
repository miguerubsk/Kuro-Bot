"""
Eventos de progreso que envía Anime-Automator (patrón estrategia + registro).

Cada tipo de evento («episode_done», «job_complete»…) tiene su clase. Para
atender uno nuevo basta con escribir otra subclase con @on_event: el router
no se toca (abierto-cerrado).
"""

import logging
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass

from ..core.models import Status
from ..core.text import compress_ranges, e
from .admin import ADMIN_JOB, AdminNotices

log = logging.getLogger(__name__)

_HANDLERS: dict[str, type["EventHandler"]] = {}


def on_event(kind: str):
    def deco(cls):
        _HANDLERS[kind] = cls
        cls.kind = kind
        return cls
    return deco


@dataclass
class Event:
    raw: dict
    req: object
    name: str
    ep: int
    movie: bool
    error: str

    @property
    def to(self) -> int:
        return self.req.chat_id

    def get(self, key, default=None):
        return self.raw.get(key, default)


class EventHandler(ABC):
    kind = ""

    def __init__(self, kuro):
        self.k = kuro

    async def _tell(self, to: int, key: str, suffix: str = "", **kw):
        await self.k.messenger.send(to, self.k.persona.say(key, to, **kw) + suffix)

    def _to_admin(self, ev: Event) -> bool:
        """Si lo pidió el admin, ya le llega como cliente: no se le avisa dos veces."""
        return not self.k.is_admin(ev.to)

    def _progress(self, ev: Event):
        self.k.db.set_progress(ev.req.id, total=ev.get("total"), done=ev.get("done"), failed=ev.get("failed"))

    @abstractmethod
    async def handle(self, ev: Event): ...


NOTICES = 4   # avisos de progreso por encargo (más el de «completo»)


def progress_step(total: int) -> int:
    """Cada cuántos capítulos se avisa: 1 hasta NOTICES capítulos; si no, el total en NOTICES tramos."""
    return max(1, math.ceil(total / NOTICES))


def worth_telling(done: int | None, total: int | None) -> bool:
    """
    ¿Merece aviso el capítulo número `done` de `total`? El primero (ya ha
    empezado) y cada tramo: con 12, el 1, 3, 6 y 9. El último no, que
    justo después llega el de «completo». Sin total, todos.
    """
    if not total or not done:
        return True
    if done >= total:
        return False
    return done == 1 or done % progress_step(total) == 0


@on_event("episode_done")
class EpisodeDone(EventHandler):
    async def handle(self, ev):
        self._progress(ev)
        done, total = ev.get("done"), ev.get("total")
        if ev.movie or not worth_telling(done, total):  # en películas avisa job_complete
            return
        key = "ep_batch" if total and done != 1 and progress_step(total) > 1 else "ep_done"
        await self._tell(ev.to, key, name=ev.name, ep=ev.ep, n=done, total=total)


@on_event("episode_retry")
class EpisodeRetry(EventHandler):
    async def handle(self, ev):
        if int(ev.get("attempt") or 1) == 1:  # solo el primero, sin agobiar
            await self._tell(ev.to, "movie_retry" if ev.movie else "ep_retry", name=ev.name, ep=ev.ep,
                             delay=ev.get("delay", "un rato"))


@on_event("episode_fallback")
class EpisodeFallback(EventHandler):
    async def handle(self, ev):
        await self._tell(ev.to, "ep_fallback", name=ev.name, ep=ev.ep)


@on_event("episode_failed")
class EpisodeFailed(EventHandler):
    async def handle(self, ev):
        self._progress(ev)
        to_admin = self._to_admin(ev)
        detail = f"\n<code>{e(ev.error)}</code>"
        if not ev.movie:
            await self._tell(ev.to, "ep_failed", "" if to_admin else detail, name=ev.name, ep=ev.ep)
        if to_admin:
            await self._tell(self.k.admin, "admin_movie_failed" if ev.movie else "admin_ep_failed",
                             name=ev.name, ep=ev.ep, req_id=ev.req.id, who=ev.req.user_name, error=ev.error)
        elif ev.movie:  # el admin pidió la peli: el detalle del error va en su mensaje
            await self._tell(ev.to, "movie_failed", detail, name=ev.name)


@on_event("episodes_cancelled")
class EpisodesCancelled(EventHandler):
    """Capítulos que el miauestro ha quitado de la cola: un solo aviso con todos (al miauestro no, que lo ha hecho él)."""

    async def handle(self, ev):
        self._progress(ev)
        eps = ev.get("episodes") or []
        if eps:
            await self._tell(ev.to, "ep_cancelled", name=ev.name, count=len(eps), ranges=compress_ranges(eps))


@on_event("job_complete")
class JobComplete(EventHandler):
    async def handle(self, ev):
        done, failed, cancelled = ev.get("done") or [], ev.get("failed") or [], ev.get("cancelled") or []
        req, to, to_admin = ev.req, ev.to, self._to_admin(ev)
        self.k.db.set_progress(req.id, total=len(done) + len(failed) + len(cancelled), done=len(done),
                               failed=len(failed))
        # sin nada descargado se da por fallido: devuelve el cupo
        self.k.db.set_status(req.id, Status.COMPLETED if done else Status.FAILED)
        msg = self._summary(ev, done, failed, cancelled, to_admin)
        if msg:
            await self.k.messenger.send(to, msg)
        if to_admin and (done or failed):   # si lo ha quitado todo él, ya lo sabe
            await self._tell_admin(ev, done, failed)

    async def _tell_admin(self, ev: Event, done: list, failed: list):
        """El resumen para el miauestro de un encargo de un cliente."""
        failed_html = f" ({compress_ranges(failed)})" if failed and not ev.movie else ""
        await self._tell(self.k.admin, "admin_job_done", req_id=ev.req.id, who=ev.req.user_name, name=ev.name,
                         done=len(done), failed=len(failed), failed_html=failed_html)

    def _summary(self, ev: Event, done: list, failed: list, cancelled: list, to_admin: bool) -> str | None:
        """
        Lo que se le cuenta a quien lo pidió, en un solo mensaje (nada si es el
        miauestro y ya lo supo por episode_failed), con lo quitado de la cola.
        """
        say = self.k.persona.to(ev.to)
        if cancelled and not (done or failed):
            return say("job_cancelled", name=ev.name)
        text = self._outcome(ev, say, done, failed, to_admin)
        if not cancelled:
            return text
        note = say("cancelled_note", count=len(cancelled), ranges=compress_ranges(cancelled))
        return f"{text}\n{note}" if text else note

    @staticmethod
    def _outcome(ev: Event, say, done: list, failed: list, to_admin: bool) -> str | None:
        """Cómo ha ido lo que no se quitó de la cola."""
        if not done:
            return None if (ev.movie and not to_admin) else say("movie_failed" if ev.movie else "job_failed",
                                                                name=ev.name)
        if ev.movie:
            return say("movie_done", name=ev.name)
        if failed:
            return say("job_done_partial", name=ev.name, done=len(done), failed=len(failed),
                       failed_ranges=compress_ranges(failed))
        return say("job_done_all", name=ev.name, done=len(done))


class WatchEvents:
    """
    Capítulos que llegan por un seguimiento semanal (webhook de change-detection
    en Anime-Automator, job_id «watch:…»). Kuro avisa a los clientes que siguen
    esa URL. Al miauestro se lo cuenta aparte, con el aviso de Anime-Automator
    (job_id «admin», events/admin.py).
    """

    async def handle(self, k, raw: dict):
        if raw.get("event") != "episode_done" or raw.get("kind") == "movie":
            return
        name, ep = raw.get("name") or "", int(raw.get("episode") or 0)
        followers = self._clients_following(k, raw.get("watch_url") or "")
        for t in followers:
            await k.messenger.send(t.chat_id, k.persona.say("track_ep_done", t.chat_id,
                                                            name=name or t.title, ep=ep))
        if followers:
            log.info("Capítulo %s de %s (seguimiento): avisados %s cliente(s)", ep, name, len(followers))

    @staticmethod
    def _clients_following(k, url: str) -> list:
        """Un seguimiento activo por cliente que vigila esa URL (el miauestro no cuenta)."""
        by_chat = {}
        for t in k.db.track_active_for_url(url):
            if not k.is_admin(t.chat_id):
                by_chat.setdefault(t.chat_id, t)
        return list(by_chat.values())


class EventRouter:
    def __init__(self, kuro):
        self.k = kuro
        self.handlers = {kind: cls(kuro) for kind, cls in _HANDLERS.items()}
        self.watch = WatchEvents()
        self.admin = AdminNotices()

    def _parse(self, raw: dict) -> Event | None:
        try:
            req = self.k.db.get(int(raw.get("job_id")))
        except (TypeError, ValueError):
            req = None
        if not req:
            return None
        return Event(raw=raw, req=req, name=raw.get("name") or req.title, ep=int(raw.get("episode") or 0),
                     movie=raw.get("kind") == "movie" or req.movie, error=str(raw.get("error", ""))[:500])

    async def route(self, raw: dict):
        if str(raw.get("job_id") or "") == ADMIN_JOB:
            return await self.admin.handle(self.k, raw)
        if str(raw.get("job_id") or "").startswith("watch:"):
            return await self.watch.handle(self.k, raw)
        ev = self._parse(raw)
        if ev is None:
            log.warning("Evento de una petición desconocida: %s", raw)
            return
        kind = raw.get("event")
        log.info("Evento %s de la petición #%s (cap. %s)", kind, ev.req.id, ev.ep or "-")
        handler = self.handlers.get(kind)
        if handler is None:
            log.warning("Tipo de evento desconocido: %s", raw)
            return
        await handler.handle(ev)
