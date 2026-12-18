"""Seguimiento semanal: aceptar/rechazar la oferta, la decisión del admin, /seguimientos y dejar de seguir."""

from ..core.models import TrackStatus
from ..tracking import Tracker
from ..ui.tracks import CARD, LISTED, PAGE, Page, card_caption, card_keyboard, short_name  # noqa: F401
from .base import HTML, Access, ButtonCommand, ChatCommand, register


class TrackButton(ButtonCommand):
    """Botón con el id del seguimiento; solo vale para su dueño (o para el admin, si owner_only=False)."""
    owner_only = True
    auto_answer = False

    async def execute(self, ctx):
        t = self.k.db.track_get(int(ctx.parts[0]))
        if t is None:
            return await ctx.alert(ctx.say("track_gone"))
        if t.chat_id != ctx.chat_id and (self.owner_only or not ctx.is_admin):
            return await ctx.alert(ctx.say("not_authorized"))
        await ctx.query.answer()
        await self.run(ctx, t)

    async def run(self, ctx, t): ...


@register
class TrackYes(TrackButton):
    pattern = rf"^{Tracker.YES}:\d+$"

    async def run(self, ctx, t):
        await ctx.query.edit_message_reply_markup(None)
        text = await self.k.tracker.accept(t)
        await ctx.query.edit_message_text(text, parse_mode=HTML)


@register
class TrackNo(TrackButton):
    pattern = rf"^{Tracker.NO}:\d+$"

    async def run(self, ctx, t):
        await ctx.query.edit_message_text(await self.k.tracker.decline(t), parse_mode=HTML)


@register
class TrackDecision(ButtonCommand):
    pattern = rf"^({Tracker.APPROVE}|{Tracker.REJECT}):\d+$"
    access = Access.ADMIN
    denied_key = "not_admin"
    auto_answer = False

    async def execute(self, ctx):
        tr = self.k.tracker
        t = self.k.db.track_get(int(ctx.parts[0]))
        if t is None:
            return await ctx.alert(ctx.say("track_gone"))
        if t.status not in TrackStatus.OPEN:
            return await ctx.alert(ctx.say("already_decided", status=t.status))
        head = tr.admin_text(t)
        if ctx.query.data.startswith(Tracker.REJECT):
            await ctx.query.answer("Rechazado")
            return await ctx.query.edit_message_text(head + "\n\n" + await tr.reject(t), parse_mode=HTML,
                                                     disable_web_page_preview=True)
        await ctx.query.answer("Marchando…")
        ok, text = await tr.approve(t)
        t = self.k.db.track_get(t.id)
        await ctx.query.edit_message_text(tr.admin_text(t) + "\n\n" + text, parse_mode=HTML,
                                          disable_web_page_preview=True,
                                          reply_markup=None if ok else tr.admin_keyboard(t, retry=True))


@register
class TrackStop(TrackButton):
    pattern = rf"^{Tracker.STOP}:\d+$"
    owner_only = False

    async def run(self, ctx, t):
        mine = t.chat_id == ctx.chat_id
        stopped = await self.k.tracker.stop(t, None if mine else "track_stopped_by_boss")
        said = ctx.say("track_stopped" if stopped else "track_gone", title=t.title)
        if not ctx.query.message.photo:
            # un listado de antes (solo texto): se contesta ahí y llega la página nueva aparte
            await ctx.query.edit_message_text(said, parse_mode=HTML)
            return await Seguimientos.send(self.k, ctx)
        await self.k.cards.replace(ctx.query, *await Seguimientos.page(self.k, ctx.chat_id, t.chat_id, intro=said))


@register
class TrackCard(TrackButton):
    """La ficha de un anime seguido, con sus botones."""
    pattern = rf"^{CARD}:\d+$"
    owner_only = False

    async def run(self, ctx, t):
        d = (await self.k.site.details([t.post_id])).get(t.post_id)
        who = Page.of([t], ctx.chat_id, t.chat_id, admin=True).who if ctx.is_admin else ""
        await _show(self.k, ctx, d, card_caption(t, d, who), card_keyboard(t))


@register
class TrackPage(ButtonCommand):
    """Pasar de página (de persona) o volver de una ficha a su página."""
    pattern = rf"^{PAGE}:-?\d+$"
    auto_answer = False

    async def execute(self, ctx):
        owner = int(ctx.parts[0])
        if owner != ctx.chat_id and not ctx.is_admin:
            return await ctx.alert(ctx.say("not_authorized"))
        await ctx.query.answer()
        await _show(self.k, ctx, *await Seguimientos.page(self.k, ctx.chat_id, owner))


async def _show(kuro, ctx, d, text, kb):
    """En el mensaje del botón si es una ficha; si es un listado viejo de texto, en uno nuevo."""
    if ctx.query.message.photo:
        return await kuro.cards.replace(ctx.query, d, text, kb)
    await kuro.cards.post(ctx.bot, ctx.chat_id, d, text, kb)


@register
class Seguimientos(ChatCommand):
    names = ("seguimientos", "vigilar")

    @staticmethod
    async def page(kuro, chat_id: int, owner: int | None = None, intro: str = ""):
        """(portada, texto, teclado) de la página de `owner` (o la primera) para quien mira desde `chat_id`."""
        say = kuro.persona.to(chat_id)
        admin = kuro.is_admin(chat_id)
        items = kuro.db.track_list(None if admin else chat_id, LISTED) if kuro.tracker.enabled else []
        if not items:
            text = say("track_none" if kuro.tracker.enabled else "track_disabled")
            return None, "\n\n".join(x for x in (intro, text) if x), None
        page = Page.of(items, chat_id, owner, admin)
        foot = "" if admin else say("track_list_limit", count=kuro.db.track_counted(chat_id), limit=kuro.tracker.limit)
        text = page.caption(say("track_list_head", count=len(page.items)), foot, intro, admin)
        first = page.items[0].post_id
        return (await kuro.site.details([first])).get(first), text, page.keyboard()

    @staticmethod
    async def send(kuro, ctx):
        d, text, kb = await Seguimientos.page(kuro, ctx.chat_id)
        if kb is None:
            return await ctx.reply(text)
        await kuro.cards.post(ctx.bot, ctx.chat_id, d, text, kb)

    async def execute(self, ctx):
        await self.send(self.k, ctx)
