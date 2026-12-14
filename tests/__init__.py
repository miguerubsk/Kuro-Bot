"""La web de los tests es inventada: los SITE_* se fijan antes de importar el bot."""

import os

os.environ["SITE_BASE"] = "https://anime.example"
os.environ["SITE_PASTE_BASE"] = "https://paste.pastes.example"
os.environ["SITE_HOSTS"] = "anime.example,pastes.example"
os.environ["SITE_TITLE_SUFFIX"] = " - Pastes! Calidad"
os.environ["SITE_NAME"] = "Pastes"
