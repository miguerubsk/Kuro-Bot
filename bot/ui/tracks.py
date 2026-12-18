"""
/seguimientos con aspecto de ficha: una página por persona (portada y la
lista de lo que sigue, un botón por anime) y la ficha de cada anime
(portada, cuándo se vigila, sinopsis y los botones para controlarlo).

    tkp:<chat_id>   la página de esa persona (el cliente, solo la suya)
    tkf:<id>        la ficha de un seguimiento
    tks:<id>        dejar de seguirlo (Tracker.STOP)
"""

import re
from dataclasses import dataclass

from telegram import InlineKeyboardMarkup

from ..core.models import TrackStatus
from ..core.text import e, plain
from ..services.site import Details
from ..tracking import Tracker
from ..tracking.schedule import Schedule
from .cards import CAPTION_MAX, cut
from .keyboards import button, pager_row

# prefijos de callback_data (no cambiarlos: los botones viejos se quedan en los chats)
PAGE, CARD = "tkp", "tkf"
LISTED = (TrackStatus.ACTIVE, TrackStatus.PENDING, TrackStatus.PROCESSING, TrackStatus.FAILED)
_STATE = {TrackStatus.ACTIVE: "", TrackStatus.PENDING: "⏳ pendiente del miauestro"}
SHARED = "🤝 compartida, no gasta cupo"


def short_name(user_name: str) -> str:
    """«luis sagarvinaga (@Luisito_kun)» -> «@Luisito_kun» (o el nombre, si no tiene usuario)."""
    m = re.search(r"\((@[^)]+)\)", user_name or "")
    return m.group(1) if m else (user_name or "?").strip()


def _notes(t, admin: bool) -> list[str]:
    """Cuándo se vigila, cómo va y si gasta cupo (al admin no le importa el cupo)."""
    state = _STATE.get(t.status, "⚠️ falló al crearse")
    return [Schedule.from_dict(t.schedule).describe()] + [x for x in (state, not admin and t.shared and SHARED) if x]


@dataclass
class Page:
    """La página de una persona: sus seguimientos y entre qué páginas se puede pasar."""
    owner: int
    items: list            # sus seguimientos
    owners: list[int]      # todas las páginas, en orden (una sola para un cliente)
    who: str = ""          # de quién es (solo se lo dice al admin)

    @staticmethod
    def of(items: list, viewer: int, owner: int | None, admin: bool, boss_label: str = "tú") -> "Page":
        """La página de `owner` (o la primera) entre las de `items`: la del que mira y luego por nombre."""
        names = {t.chat_id: short_name(t.user_name) for t in items}
        owners = sorted(names, key=lambda c: (c != viewer, names[c].casefold(), c))
        owner = owner if owner in owners else owners[0]
        mine = [t for t in items if t.chat_id == owner]
        who = (boss_label if owner == viewer else names[owner]) if admin else ""
        return Page(owner, mine, owners, who)

    def caption(self, head: str, foot: str, intro: str, admin: bool) -> str:
        """Cabecera, una línea por anime y el pie; si no cabe, solo los títulos (los botones están todos)."""
        top = [x for x in (intro, head + (f"\n👤 <b>{e(self.who)}</b>" if self.who else "")) if x]
        full = [f"📡 <b>{e(t.title)}</b>\n    {e(' — '.join(_notes(t, admin)))}" for t in self.items]
        titles = [f"📡 <b>{e(t.title)}</b>" for t in self.items]
        for body in (full, titles, []):
            text = "\n".join(["\n\n".join(top), *body] + ([foot] if foot else []))
            if len(plain(text)) <= CAPTION_MAX:
                break
        return text

    def keyboard(self) -> InlineKeyboardMarkup:
        rows = [[button(f"📡 {plain(t.title)}", f"{CARD}:{t.id}", 40)] for t in self.items]
        if len(self.owners) > 1:
            rows.append(pager_row(lambda i: f"{PAGE}:{self.owners[i]}", self.owners.index(self.owner),
                                  len(self.owners)))
        return InlineKeyboardMarkup(rows)


def card_caption(t, d: Details | None, who: str = "") -> str:
    """Título, cómo va la guardia (y de quién es, para el admin) y la sinopsis."""
    d = d or Details()
    notes = _notes(t, admin=bool(who)) + ([f"👤 {who}"] if who else []) + ([d.genres] if d.genres else [])
    head = f"<b>{e(t.title)}</b>\n<i>{e(' · '.join(notes))}</i>"
    syn = d.synopsis or "(Sin sinopsis, nya.)"
    return f"{head}\n\n{e(cut(syn, CAPTION_MAX - len(plain(head)) - 2))}"


def card_keyboard(t) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([[button("🗑 Dejar de seguir", f"{Tracker.STOP}:{t.id}")],
                                 [button("⬅️ Volver", f"{PAGE}:{t.chat_id}")]])
