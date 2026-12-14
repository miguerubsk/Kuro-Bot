"""/audios: revisar la biblioteca y elegir qué animes arreglar (con Anime-Automator falso)."""

from bot.handlers.audios import PER_PAGE, Audios, AudiosButton, render
from tests.test_flows import ADMIN, CLIENT, KuroTest

GROUPS = [{"id": f"{i:010x}", "name": f"Anime {i:02d}", "files": i + 1, "audio": i + 1, "subs": 0,
           "order": i % 2} for i in range(PER_PAGE + 3)]


def overview(**kw):
    base = {"status": "idle", "task": {"kind": "", "done": 0, "total": 0}, "scanned_at": 1_700_000_000,
            "checked_files": 500, "bad_files": sum(g["files"] for g in GROUPS), "groups": list(GROUPS)}
    base.update(kw)
    return base


class FakeDefaults:
    def __init__(self):
        self.state = overview()
        self.scans, self.fixes = [], []

    async def library_defaults(self):
        return dict(self.state)

    async def library_defaults_scan(self, force=False):
        self.scans.append(force)
        return {**self.state, "status": "running", "result": "started",
                "task": {"kind": "scan", "done": 0, "total": 0}}

    async def library_defaults_fix(self, ids):
        self.fixes.append(list(ids))
        return {**self.state, "result": "started"}


class AudiosTest(KuroTest):
    def setUp(self):
        super().setUp()
        self.fake = FakeDefaults()
        for name in ("library_defaults", "library_defaults_scan", "library_defaults_fix"):
            setattr(self.automator, name, getattr(self.fake, name))

    async def test_lists_groups_with_pages(self):
        await self.type(Audios, ADMIN)
        msg = self.bot.to(ADMIN)[-1]
        self.assertIn("11</b> animes", msg.text)
        self.assertIn("Anime 01 — 2 (audio 2, orden 1)", msg.text)
        data = self.buttons(msg)
        self.assertIn(f"aud:tg:{GROUPS[0]['id']}:0", data)
        self.assertNotIn(f"aud:tg:{GROUPS[PER_PAGE]['id']}:0", data)   # en la página 2
        self.assertIn("aud:pg:1", data)
        self.assertNotIn("aud:fix", data)                                # nada marcado todavía
        self.assertTrue(all(len(d.encode()) <= 64 for d in data))

    async def test_select_and_fix(self):
        await self.type(Audios, ADMIN)
        msg = self.bot.to(ADMIN)[-1]
        q = await self.press(AudiosButton, ADMIN, f"aud:tg:{GROUPS[1]['id']}:0", message=msg)
        q = await self.press(AudiosButton, ADMIN, f"aud:tg:{GROUPS[3]['id']}:0", message=q.message)
        self.assertIn("aud:fix", self.buttons(q.message))
        self.assertIn("Marcados: <b>2</b>", q.message.text)
        await self.press(AudiosButton, ADMIN, "aud:fix", message=q.message)
        self.assertEqual(self.fake.fixes, [sorted([GROUPS[1]["id"], GROUPS[3]["id"]])])

    async def test_select_all_then_none(self):
        q = await self.press(AudiosButton, ADMIN, "aud:all:0")
        self.assertIn(f"Marcados: <b>{len(GROUPS)}</b>", q.message.text)
        q = await self.press(AudiosButton, ADMIN, "aud:none:0", message=q.message)
        self.assertNotIn("aud:fix", self.buttons(q.message))

    async def test_scan_and_progress(self):
        q = await self.press(AudiosButton, ADMIN, "aud:scan")
        self.assertEqual(self.fake.scans, [False])
        self.assertIn("Revisando", q.message.text)
        self.fake.state = overview(status="running", task={"kind": "scan", "done": 40, "total": 120})
        q = await self.press(AudiosButton, ADMIN, "aud:pg:0", message=q.message)
        self.assertIn("40 de 120", q.message.text)
        self.assertEqual(self.buttons(q.message), ["aud:pg:0"])

    async def test_never_scanned_and_all_good(self):
        self.assertIn("aud:scan", [b.callback_data for row in render(overview(scanned_at=0, groups=[]), set())[1]
                                   .inline_keyboard for b in row])
        text, _ = render(overview(groups=[], bad_files=0), set())
        self.assertIn("Todo bien", text)

    async def test_busy_shows_alert(self):
        async def busy(ids):
            return {**self.fake.state, "status": "running", "result": "busy"}
        self.automator.library_defaults_fix = busy
        await self.press(AudiosButton, ADMIN, f"aud:tg:{GROUPS[0]['id']}:0")
        q = await self.press(AudiosButton, ADMIN, "aud:fix")
        self.assertTrue(q.answers[-1][1])

    async def test_admin_only(self):
        await self.type(Audios, CLIENT)
        self.assertNotIn("animes", self.bot.to(CLIENT)[-1].text)
        q = await self.press(AudiosButton, CLIENT, "aud:scan")
        self.assertTrue(q.answers[0][1])
        self.assertEqual(self.fake.scans, [])
