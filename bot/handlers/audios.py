"""
/audios (miauestro): revisar la biblioteca y elegir qué animes arreglar.

Todo lo de la biblioteca debe tener el audio japonés por defecto (y el
primero: hay reproductores que cogen el primer audio) y los subtítulos en
español. Anime-Automator revisa los archivos (en segundo plano,
avisa por su Telegram al terminar) y aquí se ven agrupados por anime: se
marcan los que se quieran arreglar y se arreglan de una vez (las marcas se
cambian en la cabecera del .mkv; el orden obliga a rehacer el archivo, sin
volver a descargarlo).

Botones (callback_data «aud:…», siempre < 64 bytes):
    aud:scan / aud:force      revisar (lo cambiado / todo otra vez)
    aud:pg:<pág>              ver otra página (y refrescar el estado)
    aud:tg:<id>:<pág>         marcar/desmarcar un anime
    aud:all:<pág> / aud:none:<pág>
    aud:fix                   arreglar los marcados
"""

import html
import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest

from ..core.text import fmt_date
from .base import Access, ButtonCommand, ChatCommand, register

log = logging.getLogger(__name__)

PER_PAGE = 8
SELECTED = "audios_selected"


def _btn(text: str, data: str) -> InlineKeyboardButton:
    return InlineKeyboardButton(text, callback_data=data)


def _short(name: str, n: int = 34) -> str:
    return name if len(name) <= n else name[: n - 1] + "…"


def render(data: dict, selected: set, page: int = 0) -> tuple[str, InlineKeyboardMarkup | None]:
    """El mensaje de /audios para ese estado de Anime-Automator."""
    status = data.get("status")
    if status in ("unreachable", "http_error", "unauthorized"):
        return "⚠️ Anime-Automator no responde ahora mismo. Prueba en un rato.", \
            InlineKeyboardMarkup([[_btn("🔄 Reintentar", f"aud:pg:{page}")]])

    task = data.get("task") or {}
    if status == "running":
        what = "Revisando la biblioteca" if task.get("kind") == "scan" else "Arreglando las pistas"
        done, total = task.get("done", 0), task.get("total", 0)
        progress = f"{done} de {total}" if total else "preparando la lista"
        return f"⏳ {what}… ({progress})\nTe aviso al terminar.", \
            InlineKeyboardMarkup([[_btn("🔄 Actualizar", f"aud:pg:{page}")]])

    groups = data.get("groups") or []
    scanned = data.get("scanned_at") or 0
    if not scanned:
        return ("🎧 Aún no he revisado la biblioteca.\n\nMiro qué archivos no tienen el audio japonés y "
                "los subtítulos en español por defecto, y luego eliges cuáles arreglar."), \
            InlineKeyboardMarkup([[_btn("🔍 Revisar la biblioteca", "aud:scan")]])

    when = fmt_date(scanned)
    if not groups:
        return (f"✅ Todo bien: los {data.get('checked_files', 0)} archivos tienen el audio japonés y los "
                f"subtítulos en español por defecto.\n<i>Revisado el {when}.</i>"), \
            InlineKeyboardMarkup([[_btn("🔍 Revisar de nuevo", "aud:scan")]])

    ids = {g["id"] for g in groups}
    selected &= ids
    pages = max(1, -(-len(groups) // PER_PAGE))
    page = min(max(page, 0), pages - 1)
    shown = groups[page * PER_PAGE:(page + 1) * PER_PAGE]

    lines = [f"🎧 <b>{data.get('bad_files', 0)}</b> archivos en <b>{len(groups)}</b> animes sin el audio "
             f"japonés / subtítulos en español por defecto.", f"<i>Revisado el {when}.</i>", ""]
    for g in shown:
        what = []
        if g.get("audio"):
            what.append(f"audio {g['audio']}")
        if g.get("subs"):
            what.append(f"subs {g['subs']}")
        if g.get("order"):
            what.append(f"orden {g['order']}")
        mark = "☑️" if g["id"] in selected else "▫️"
        lines.append(f"{mark} {html.escape(g['name'])} — {g['files']} ({', '.join(what)})")
    lines.append("")
    lines.append("Marca los que quieras arreglar." if not selected
                 else f"Marcados: <b>{len(selected)}</b> animes.")

    rows = [[_btn(("☑️ " if g["id"] in selected else "▫️ ") + _short(g["name"]), f"aud:tg:{g['id']}:{page}")]
            for g in shown]
    if pages > 1:
        nav = []
        if page > 0:
            nav.append(_btn("◀️", f"aud:pg:{page - 1}"))
        nav.append(_btn(f"{page + 1}/{pages}", f"aud:pg:{page}"))
        if page < pages - 1:
            nav.append(_btn("▶️", f"aud:pg:{page + 1}"))
        rows.append(nav)
    rows.append([_btn("Marcar todos", f"aud:all:{page}"), _btn("Ninguno", f"aud:none:{page}")])
    last = [_btn("🔍 Revisar de nuevo", "aud:scan")]
    if selected:
        last.insert(0, _btn(f"🛠️ Arreglar ({len(selected)})", "aud:fix"))
    rows.append(last)
    return "\n".join(lines), InlineKeyboardMarkup(rows)


def _selected(ctx) -> set:
    return ctx.context.chat_data.setdefault(SELECTED, set())


@register
class Audios(ChatCommand):
    names = ("audios",)
    access = Access.ADMIN

    async def execute(self, ctx):
        data = await self.k.automator.library_defaults()
        text, kb = render(data, _selected(ctx))
        await ctx.reply(text, reply_markup=kb)


@register
class AudiosButton(ButtonCommand):
    pattern = r"^aud:(scan|force|fix|pg:\d+|all:\d+|none:\d+|tg:[0-9a-f]{6,16}:\d+)$"
    access = Access.ADMIN
    denied_key = "not_admin"
    auto_answer = False   # se responde una sola vez, con aviso si está ocupado

    async def execute(self, ctx):
        action, *rest = ctx.parts
        sel = _selected(ctx)
        page = int(rest[-1]) if rest and rest[-1].isdigit() else 0
        automator = self.k.automator

        if action in ("scan", "force"):
            data = await automator.library_defaults_scan(force=action == "force")
        elif action == "fix":
            ids = sorted(sel)
            data = await automator.library_defaults_fix(ids) if ids else await automator.library_defaults()
            if data.get("result") == "started":
                log.info("Arreglando las pistas por defecto de %s animes", len(ids))
                sel.clear()
        else:
            data = await automator.library_defaults()
            ids = [g["id"] for g in data.get("groups") or []]
            if action == "tg":
                gid = rest[0]
                sel.symmetric_difference_update({gid})
            elif action == "all":
                sel.update(ids)
            elif action == "none":
                sel.clear()

        if data.get("result") == "busy":
            await ctx.alert("Ya estoy con una revisión o un arreglo; espera a que termine.")
        else:
            await ctx.query.answer()
        text, kb = render(data, sel, page)
        try:
            await ctx.query.edit_message_text(text, parse_mode="HTML", reply_markup=kb)
        except BadRequest as ex:
            if "not modified" not in str(ex).lower():
                raise
