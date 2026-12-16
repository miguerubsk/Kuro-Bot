"""Avisos de Anime-Automator para el miauestro (job_id «admin»): con frase de Kuro o, si no, tal cual."""

from tests.test_flows import ADMIN, KuroTest

BASE = {"job_id": "admin", "text": "✅ texto de respaldo"}


class AdminNoticesTest(KuroTest):
    async def notice(self, **raw):
        await self.k.events.route({**BASE, **raw})
        return self.bot.to(ADMIN)[-1].text

    async def test_episode_saved_with_path_and_progress(self):
        text = await self.notice(event="episode_done", name="Frieren", ep=7, movie=False, source="site",
                                 path="Anime/Frieren/07.mkv", progress_html="\n📊 <b>Lote</b>: 3/12")
        self.assertIn("Frieren", text)
        self.assertIn("07", text)
        self.assertIn("Anime/Frieren/07.mkv", text)
        self.assertTrue(text.endswith("📊 <b>Lote</b>: 3/12"))
        self.assertNotIn("texto de respaldo", text)

    async def test_alternative_source_is_mentioned(self):
        text = await self.notice(event="episode_done", name="X", ep=1, movie=False, source="nyaa", path="p")
        self.assertIn("<i>(", text)

    async def test_movie_variant(self):
        text = await self.notice(event="episode_done", name="Akira", ep=1, movie=True, path="PELICULAS/Akira.mkv")
        self.assertIn("Akira", text)
        self.assertIn("🎬", text)

    async def test_folder_created_reorganized_and_replaced(self):
        self.assertIn("Dandadan", await self.notice(event="folder_created", name="Dandadan",
                                                    title="Dandadan 2nd Season", path="Anime/Dandadan"))
        text = await self.notice(event="folder_reorganized", name="Dandadan", moved=12, season="Temporada 1")
        self.assertIn("12", text)
        self.assertIn("Temporada 1", text)
        text = await self.notice(event="copies_replaced", name="Dandadan",
                                 text="🧹 Anime/Dandadan: 3 capítulo(s) sustituidos")
        self.assertIn("3 capítulo(s) sustituidos", text)

    async def test_values_are_escaped_but_html_fields_are_not(self):
        text = await self.notice(event="nas_down", error="sin <NAS> & cia")
        self.assertIn("sin &lt;NAS&gt; &amp; cia", text)

    async def test_unknown_event_is_forwarded_with_kuro_prefix(self):
        text = await self.notice(event="folder_clash", name="X", files="01.mkv")
        self.assertIn("texto de respaldo", text)

    async def test_missing_data_falls_back_to_text(self):
        text = await self.notice(event="episode_done", name="X", movie=False)   # sin ep ni path
        self.assertEqual(text, "✅ texto de respaldo")

    async def test_library_check_without_problems(self):
        text = await self.notice(event="library_check_done", bad=0, animes=0, checked=500)
        self.assertIn("500", text)
