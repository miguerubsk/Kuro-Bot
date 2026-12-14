"""
Dónde está la web: su dirección, el servidor de pastes, los dominios que se
aceptan y la coletilla del título de sus pastes. Todo sale del .env
(SITE_*): en el código no se escribe nunca.
"""

import os
import re
import urllib.parse


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def _host(url: str) -> str:
    return (urllib.parse.urlparse(url).hostname or "").lower()


def _hosts() -> tuple[str, ...]:
    hosts = tuple(h.strip().lower() for h in _env("SITE_HOSTS").split(",") if h.strip())
    return hosts or tuple(h for h in (_host(_env("SITE_BASE")), _host(_env("SITE_PASTE_BASE"))) if h)


def _paste_re():
    paste = _env("SITE_PASTE_BASE").rstrip("/")
    return re.compile(r"^https?://" + re.escape(_host(paste)) + r"/\?v=(\d+)") if paste \
        else re.compile(r"(?!)")   # sin servidor de pastes no casa nada


def _name_re():
    """El nombre de la web (SITE_NAME), con guion, espacio o nada entre sus palabras."""
    words = re.findall(r"[^\W_]+", _env("SITE_NAME"))
    return re.compile(r"[\W_]?".join(map(re.escape, words)), re.IGNORECASE) if words else re.compile(r"(?!)")


# Se leen del entorno CADA VEZ que se usan (identity.BASE...), no al importar el
# módulo: así da igual qué se importe antes (las pruebas fijan su web inventada
# en tests/__init__.py, y unittest importa antes el paquete bot al buscarlas).
_ATTRS = {
    "BASE": lambda: _env("SITE_BASE").rstrip("/"),              # la web (WordPress) donde se busca
    "PASTE_BASE": lambda: _env("SITE_PASTE_BASE").rstrip("/"),  # donde están los pastes: <PASTE_BASE>/?v=<id>
    "HOSTS": _hosts,          # dominios aceptados (y subdominios); sin SITE_HOSTS, los de las dos de arriba
    "TITLE_SUFFIX": lambda: os.environ.get("SITE_TITLE_SUFFIX", ""),  # coletilla del <title> de los pastes
    "PASTE_RE": _paste_re,
    "NAME_RE": _name_re,      # para quitar las frases de autopromoción de la web (sinopsis)
}


def __getattr__(name: str):
    try:
        return _ATTRS[name]()
    except KeyError:
        raise AttributeError(name) from None
