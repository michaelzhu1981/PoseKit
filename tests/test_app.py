import io
import json
import tempfile
import unittest
import zipfile
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pypdfium2 as pdfium
from fastapi.testclient import TestClient
from PIL import Image

from app import app
from source import library as lib


def picture(color="navy", size=(256, 400)):
    output = io.BytesIO()
    Image.new("RGBA", size, color).save(output, "PNG")
    return ("pose.png", output.getvalue(), "image/png")


class PoseKitTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        seed = Path(cls.tmp.name) / "seed.sqlite3"
        with patch.object(lib, "DATABASE", seed):
            lib.initialize()
        cls.seed = seed.read_bytes()

    def setUp(self):
        database = Path(self.tmp.name) / "test.sqlite3"
        database.write_bytes(self.seed)
        self.enterContext(patch.object(lib, "DATABASE", database))
        self.client = self.enterContext(TestClient(app, headers={"X-PoseKit": "1"}))
        self.fields = dict(title="蹲姿示例", step1="屈膝", step2="蹲下", step3="保持平衡",
                           category="squatting", eyes="看向镜头", camera="斜前方45°平拍")
        self.deck = dict(title="自由编排", codes=["C05", "B01", "A01"], per_page=9)

    def state(self):
        return self.client.get("/api/library").json()

    def use_lines_library(self):
        with lib.connect() as db:
            db.execute("DELETE FROM decks WHERE id=6")
            db.execute("DELETE FROM poses WHERE code GLOB 'U*'")
            db.execute("DELETE FROM pose_numbers WHERE code GLOB 'U*'")
            db.execute("PRAGMA user_version=6")

    def use_classic_library(self):
        self.use_lines_library()
        # Simulate a version 5 library with its original 120 poses.
        with lib.connect() as db:
            db.execute("DELETE FROM decks WHERE id=5")
            db.execute("DELETE FROM poses WHERE code GLOB 'T*'")
            db.execute("DELETE FROM pose_numbers WHERE code GLOB 'T*'")
            db.execute("PRAGMA user_version=5")

    def use_previous_library(self):
        self.use_classic_library()
        # Recreate the 48-pose database before simulating edits and upgrades.
        with lib.connect() as db:
            db.execute("DELETE FROM decks WHERE id=4")
            db.execute("DELETE FROM poses WHERE code GLOB 'N*'")
            db.execute("DELETE FROM pose_numbers WHERE code GLOB 'N*'")
            db.execute("PRAGMA user_version=4")

    def add(self):
        response = self.client.post("/api/poses", data={"fields": json.dumps(self.fields)},
                                    files={"image": picture()})
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["code"]

    def test_bundled_poses(self):
        state = self.state()
        categories = {p["code"]: p["category"] for p in state["poses"]}
        self.assertEqual(len(categories), 160)
        self.assertEqual(len(state["categories"]), 12)
        prefixes = {c["id"]: c["prefix"] for c in state["categories"]}
        self.assertEqual(list(prefixes.values()), list("ABCDEFGHIJKL"))
        numbers = {p["code"]: p["display_code"] for p in state["poses"]}
        self.assertEqual(len(set(numbers.values())), 160)
        for category, prefix in prefixes.items():
            actual = sorted(numbers[key] for key, group in categories.items() if group == category)
            target = {"A": 39, "B": 17, "C": 14, "G": 12, "H": 13, "J": 11, "K": 14, "L": 0}.get(prefix, 10)
            self.assertEqual(actual, [f"{prefix}{i:02d}" for i in range(1, target + 1)])
        self.assertEqual([numbers[c] for c in ("B04", "B05", "C03", "C05", "D13", "D15", "D24")],
                         ["K01", "B04", "G01", "H01", "A13", "C03", "K03"])
        self.assertNotIn("other", categories.values())
        self.assertEqual([categories[f"C0{i}"] for i in range(1, 7)],
                         ["leaning", "leaning", "motion", "motion", "back", "back"])
        self.assertEqual(categories["B06"], "stairs")
        self.assertEqual(categories["B04"], "props")
        self.assertEqual(state["decks"][-1]["codes"], list(categories)[:24])
        self.assertEqual(state["decks"][-2]["codes"], ["A01", "A06", "B01", "B03", "C02", "C05"])
        extra = state["decks"][-3]
        self.assertEqual(extra["per_page"], 12)
        self.assertEqual(extra["codes"], [f"D{i:02}" for i in range(1, 25)])
        self.assertEqual(Counter(categories[code] for code in extra["codes"]),
                         dict(squatting=3, kneeling=3, lying=3, table=3, standing=1,
                              sitting=1, leaning=2, motion=2, back=2, stairs=2, props=2))
        for page in (1, 2):
            result = self.client.post(f"/api/render/preview?page={page}", json={
                k: extra[k] for k in ("title", "per_page", "codes")
            })
            result.raise_for_status()
            self.assertEqual(Image.open(io.BytesIO(result.content)).size, (1191, 1684))

    def test_classic_collection(self):
        state = self.state()
        deck = state["decks"][-4]
        self.assertEqual(deck["codes"], [f"N{i:02}" for i in range(1, 73)])
        self.assertEqual(deck["per_page"], 12)
        codes = {p["code"]: p["display_code"] for p in state["poses"]}
        for code, fields, number in lib._illustrations("poses-v3.txt"):
            self.assertEqual(codes[code], f"{lib.CATEGORIES[fields.category][0]}{number:02d}")
        self.assertEqual(len({p["title"] for p in state["poses"]}), 160)
        self.assertEqual(len({tuple(p[f"step{i}"] for i in (1, 2, 3)) for p in state["poses"]}), 160)
        with lib.connect() as db:
            self.assertEqual(db.execute("SELECT COUNT(DISTINCT thumb) FROM poses").fetchone()[0], 160)
        for page in range(1, 7):
            self.client.post(f"/api/render/preview?page={page}", json={
                k: deck[k] for k in ("title", "per_page", "codes")
            }).raise_for_status()

    def test_lines_collection(self):
        state = self.state()
        deck = state["decks"][-5]
        self.assertEqual(deck["title"], "人像摆姿速查卡 · 线条篇")
        self.assertEqual(deck["per_page"], 12)
        self.assertEqual(deck["codes"], [f"T{i:02}" for i in range(1, 25)])
        poses = {p["code"]: p for p in state["poses"]}
        for code, fields, number in lib._illustrations("poses-v4.txt"):
            self.assertEqual(poses[code]["display_code"], f"{lib.CATEGORIES[fields.category][0]}{number:02d}")
            self.assertEqual(poses[code]["title"], fields.title)
            self.assertEqual(poses[code]["category"], fields.category)
        for page in (1, 2):
            self.client.post(f"/api/render/preview?page={page}", json={
                k: deck[k] for k in ("title", "per_page", "codes")
            }).raise_for_status()
        self.client.post("/api/decks", json=dict(self.deck, codes=list(poses))).raise_for_status()
        self.assertEqual(self.client.post("/api/decks", json=dict(
            self.deck, codes=[*poses, "X99"])).status_code, 422)

    def test_supplement_collection(self):
        state = self.state()
        deck = state["decks"][0]
        self.assertEqual(deck["title"], "人像摆姿速查卡 · 线条篇补充")
        self.assertEqual(deck["per_page"], 9)
        groups = [7, 8, 9, 10, 11, 14, 15, 16, 17, 20, 25, 26, 27, 28, 29, 30]
        self.assertEqual(deck["codes"], [f"U{i:02}" for i in groups])
        poses = {p["code"]: p for p in state["poses"]}
        for code, fields, number in lib._illustrations("poses-v5.txt"):
            self.assertEqual(poses[code]["display_code"], f"{lib.CATEGORIES[fields.category][0]}{number:02d}")
            self.assertEqual(poses[code]["title"], fields.title)
        for page in (1, 2):
            self.client.post(f"/api/render/preview?page={page}", json={
                k: deck[k] for k in ("title", "per_page", "codes")
            }).raise_for_status()

    def test_supplement_upgrade(self):
        self.use_lines_library()
        self.client.put("/api/poses/T12/favorite?value=true").raise_for_status()
        self.client.delete("/api/poses/T11").raise_for_status()
        self.fields["category"] = "standing"
        uploaded = self.add()
        before = self.state()
        original = lib.original
        with patch.object(lib, "original", lambda c: original("missing" if c == "U30" else c)):
            with self.assertRaises(FileNotFoundError):
                lib.initialize()
        self.assertEqual(self.state(), before)
        lib.initialize()
        after = self.state()
        self.assertEqual(after["poses"][:-16], before["poses"])
        self.assertEqual(after["decks"][1:], before["decks"])
        numbers = {p["code"]: p["display_code"] for p in after["poses"]}
        self.assertEqual((numbers[uploaded], numbers["U09"], numbers["U08"]), ("A31", "A32", "J11"))
        self.client.delete("/api/poses/U07").raise_for_status()
        edited = self.state()
        lib.initialize()
        self.assertEqual(self.state(), edited)

    def test_lines_upgrade_is_atomic_and_preserves_local_data(self):
        self.use_classic_library()
        self.client.put("/api/poses/N01/favorite?value=true").raise_for_status()
        self.client.delete("/api/poses/B02").raise_for_status()
        self.fields["category"] = "standing"
        uploaded = self.add()
        self.client.post("/api/decks", json=dict(self.deck, codes=[uploaded, "N01"])).raise_for_status()
        before = self.state()
        original = lib.original
        with patch.object(lib, "original", lambda c: original("missing" if c == "T12" else c)):
            with self.assertRaises(FileNotFoundError):
                lib.initialize()
        with lib.connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 5)
        self.assertEqual(self.state(), before)
        lib.initialize()
        after = self.state()
        self.assertEqual(after["poses"][:-40], before["poses"])
        self.assertEqual(after["decks"][2:], before["decks"])
        numbers = {p["code"]: p["display_code"] for p in after["poses"]}
        self.assertEqual((numbers[uploaded], numbers["T01"], numbers["T11"]), ("A21", "A22", "B11"))
        self.client.delete("/api/poses/T02").raise_for_status()
        edited = self.state()
        lib.initialize()
        self.assertEqual(self.state(), edited)

    def test_classic_upgrade_reserves_user_numbers_and_is_atomic(self):
        self.use_previous_library()
        uploaded = self.add()
        self.client.put(f"/api/poses/{uploaded}/favorite?value=true").raise_for_status()
        self.client.delete("/api/poses/A12").raise_for_status()
        self.client.post("/api/decks", json=dict(self.deck, codes=[uploaded, "C05"])).raise_for_status()
        before = self.state()
        original = lib.original
        with patch.object(lib, "original", lambda c: original("missing" if c == "N03" else c)):
            with self.assertRaises(FileNotFoundError):
                lib.initialize()
        with lib.connect() as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 4)
        self.assertEqual(self.state(), before)
        lib.initialize()
        after = self.state()
        self.assertEqual(after["poses"][:-112], before["poses"])
        self.assertEqual(after["decks"][3:], before["decks"])
        numbers = {p["code"]: p["display_code"] for p in after["poses"]}
        self.assertEqual((numbers[uploaded], numbers["N19"], numbers["N25"]), ("D04", "D05", "D11"))
        self.assertEqual(numbers["N01"], "A14")
        self.client.delete("/api/poses/N01").raise_for_status()
        edited = self.state()
        lib.initialize()
        self.assertEqual(self.state(), edited)

    def test_upgrade_preserves_local_changes_and_does_not_reseed(self):
        with patch.object(lib, "DATABASE", Path(self.tmp.name) / "old.sqlite3"):
            with lib.connect() as db:
                lib._create_original_library(db)
                lib._install_numbers(db)
            self.client.put("/api/poses/A01/favorite?value=true").raise_for_status()
            self.client.put("/api/poses/A01", data={"fields": json.dumps(self.fields)}).raise_for_status()
            uploaded = self.add()
            self.client.delete("/api/poses/A02").raise_for_status()
            custom = dict(self.deck, codes=[uploaded, "C05", "A01"])
            self.client.post("/api/decks", json=custom).raise_for_status()
            before = self.state()
            # Simulate the pre-numbering schema after making local changes.
            with lib.connect() as db:
                db.execute("DROP TABLE pose_numbers")
                db.execute("PRAGMA user_version=1")
            # Missing artwork must not leave partial data or advance the version.
            original = lib.original
            with patch.object(lib, "original", lambda c: original("missing" if c == "D02" else c)):
                with self.assertRaises(FileNotFoundError):
                    lib.initialize()
            with lib.connect() as db:
                self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 1)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM poses").fetchone()[0], 24)
                self.assertEqual(lib.list_decks(db), before["decks"])
            lib.initialize()
            after = self.state()
            self.assertEqual(after["poses"][:-136], before["poses"])
            self.assertEqual(after["decks"][4:], before["decks"])
            self.assertEqual([len(d["codes"]) for d in after["decks"][:4]], [16, 24, 72, 24])
            self.assertEqual(self.client.get(f"/api/poses/{uploaded}/image").status_code, 200)
            self.client.delete("/api/poses/D03").raise_for_status()
            edited = self.state()
            lib.initialize()
            self.assertEqual(self.state(), edited)

    def test_portrait_revision_refreshes_only_bundled_content(self):
        self.use_previous_library()
        defaults = {p["code"]: p for p in self.state()["poses"]}
        self.client.put("/api/poses/D15", data={"fields": json.dumps(self.fields)},
                        files={"image": picture()}).raise_for_status()
        self.client.delete("/api/poses/C06").raise_for_status()
        with lib.connect() as db:
            db.execute("DROP TABLE pose_numbers")
            db.execute("PRAGMA user_version=2")
            db.execute("""UPDATE poses SET title='分膝低蹲', step1='分开双脚蹲下',
                          eyes='看窗外', category='other', favorite=1, box='[0,0,1,1]',
                          thumb=x'00' WHERE code='D01'""")
            db.execute("UPDATE poses SET step2='弯右膝扶住大腿' WHERE code='A11'")
            before_decks = lib.list_decks(db)
        lib.initialize()
        after = self.state()
        poses = {p["code"]: p for p in after["poses"]}
        self.assertEqual(after["decks"][3:], before_decks)
        self.assertNotIn("C06", poses)
        self.assertEqual(poses["D01"], dict(defaults["D01"], eyes="看窗外", category="other",
                                            display_code="L01", favorite=True, version=2))
        self.assertEqual(poses["A11"], dict(defaults["A11"], version=2))
        self.assertEqual(poses["D15"]["title"], self.fields["title"])
        self.assertEqual((poses["D15"]["display_code"], poses["D15"]["version"]), ("D04", 2))
        thumb = self.client.get("/api/poses/D01/image?thumb=true")
        self.assertEqual(thumb.content, lib.prepare_image(lib.original("D01").read_bytes(),
                                                         seed=True)["thumb"])
        lib.initialize()
        self.assertEqual(self.state(), after)

    def test_classic_revisions_keep_custom_cues_and_replacement_photos(self):
        defaults = {p["code"]: p for p in self.state()["poses"]}
        self.client.put("/api/poses/N23", data={"fields": json.dumps(self.fields)},
                        files={"image": picture()}).raise_for_status()
        with lib.connect() as db:
            db.execute("PRAGMA user_version=7")
            db.execute("""UPDATE poses SET title='贴墙举掌', step1='背贴墙分脚站',
                          step2='两肘向外抬平', step3='双手在耳旁贴墙', thumb=x'00' WHERE code='N18'""")
            db.execute("""UPDATE poses SET title='分膝搭肘', step1='分脚蹲低',
                          eyes='看窗外', favorite=1, thumb=x'00' WHERE code='N19'""")
            db.execute("""UPDATE poses SET step1='屈右腿蹲低', step2='左腿前伸脚跟落地',
                          thumb=x'00' WHERE code='N20'""")
            db.execute("""UPDATE poses SET title='插兜阔步', step2='挺胸向前迈大步',
                          eyes='看远处', thumb=x'00' WHERE code='N42'""")
            db.execute("""UPDATE poses SET title='提袋掩笑', step3='右手轻掩嘴',
                          eyes='低头笑起来', camera='侧面跟拍', thumb=x'00' WHERE code='N45'""")
        before = self.state()
        lib.initialize()
        after = self.state()
        poses = {p["code"]: p for p in after["poses"]}
        self.assertEqual(poses["N18"], dict(defaults["N18"], version=2))
        self.assertEqual(poses["N19"], dict(defaults["N19"], eyes="看窗外", favorite=True, version=2))
        self.assertEqual(poses["N20"], dict(defaults["N20"], version=2))
        self.assertEqual(poses["N42"], dict(defaults["N42"], eyes="看远处", version=2))
        self.assertEqual(poses["N45"], dict(defaults["N45"], camera="侧面跟拍", version=2))
        self.assertEqual(poses["N23"], next(p for p in before["poses"] if p["code"] == "N23"))
        self.assertEqual(after["decks"], before["decks"])
        thumb = self.client.get("/api/poses/N19/image?thumb=true")
        self.assertEqual(thumb.content, lib.prepare_image(lib.original("N19").read_bytes(),
                                                         seed=True)["thumb"])
        lib.initialize()
        self.assertEqual(self.state(), after)

    def test_category_numbers_survive_migration_edits_and_deletion(self):
        self.use_previous_library()

        def numbers():
            return {p["code"]: p["display_code"] for p in self.state()["poses"]}

        def change(category):
            fields = dict(self.fields, category=category)
            self.client.put("/api/poses/B04", data={"fields": json.dumps(fields)}).raise_for_status()

        change("squatting")
        self.client.delete("/api/poses/D03").raise_for_status()
        uploaded = self.add()
        self.client.put(f"/api/poses/{uploaded}/favorite?value=true").raise_for_status()
        self.client.post("/api/decks", json=dict(self.deck, codes=[uploaded, "B04"])).raise_for_status()
        before = self.state()
        with lib.connect() as db:
            db.execute("DROP TABLE pose_numbers")
            db.execute("PRAGMA user_version=3")
        lib.initialize()
        after = self.state()
        self.assertEqual(after["poses"][:-112], before["poses"])
        self.assertEqual(after["decks"][3:], before["decks"])
        self.assertEqual(numbers()["B04"], "D04")
        self.assertEqual(numbers()[uploaded], "D05")
        self.client.delete(f"/api/poses/{uploaded}").raise_for_status()
        change("props")
        self.assertEqual(numbers()["B04"], "K01")
        change("squatting")
        change("squatting")
        self.assertEqual(numbers()["B04"], "D04")
        another = self.add()
        self.assertEqual(numbers()[another], "D13")
        self.assertEqual(self.state()["decks"][3]["codes"], ["B04"])

    def test_lifecycle_and_references(self):
        code = self.add()
        url = f"/api/poses/{code}"
        self.client.put(f"{url}/favorite?value=true").raise_for_status()
        self.fields.update(title="跪姿示例", category="kneeling")
        self.client.put(url, data={"fields": json.dumps(self.fields)}).raise_for_status()
        self.assertEqual(Image.open(io.BytesIO(self.client.get(url + "/image").content)).size, (256, 400))
        self.client.put(url, data={"fields": json.dumps(self.fields)},
                        files={"image": picture("green", (500, 580))}).raise_for_status()
        lib.initialize()
        pose = self.state()["poses"][-1]
        self.assertTrue(pose["favorite"])
        self.assertEqual((pose["code"], pose["category"], pose["version"]), (code, "kneeling", 2))
        self.assertEqual(pose["width"], 500)
        self.assertEqual(self.client.get(url + "/image?thumb=true").headers["content-type"], "image/webp")
        deck = dict(self.deck, codes=[code])
        saved = self.client.post("/api/decks", json=deck).json()
        self.client.post("/api/decks", json=deck).raise_for_status()
        deck["codes"] = ["C05", code, "B02"]
        deck_url = f"/api/decks/{saved['id']}"
        self.client.put(deck_url, json=deck).raise_for_status()
        self.assertEqual(self.state()["decks"][1]["codes"], deck["codes"])
        self.client.delete(url).raise_for_status()
        lib.initialize()
        state = self.state()
        self.assertEqual(len(state["decks"]), 7)
        self.assertEqual(state["decks"][0]["codes"], ["C05", "B02"])
        self.client.delete(deck_url).raise_for_status()
        self.assertEqual(len(self.state()["decks"]), 6)
        self.assertNotEqual(self.add(), code)

    def test_invalid_inputs(self):
        for change in ({"codes": []}, {"codes": ["A01", "A01"]}, {"codes": ["C99"]},
                       {"title": "  "}, {"per_page": 4}, {"title": "无效😀"}):
            deck = dict(self.deck, **change)
            self.assertEqual(self.client.post("/api/decks", json=deck).status_code, 422)
        for category, image in (("unknown", picture()), ("lying", picture("white")),
                                ("sitting", ("pose.png", b"not a PNG", "image/png"))):
            data = {"fields": json.dumps(dict(self.fields, category=category))}
            response = self.client.post("/api/poses", data=data, files={"image": image})
            self.assertEqual(response.status_code, 422)
        self.assertEqual(len(self.state()["poses"]), 160)
        self.assertEqual(self.client.post("/api/render/preview?page=2", json=self.deck).status_code, 422)

    def test_preview_and_pdf(self):
        code = self.add()
        deck = dict(self.deck, codes=[code, "C03", "A01", "B02", "C01", "A02", "C05"], per_page=6)
        response = self.client.post("/api/render/pdf", json=deck)
        response.raise_for_status()
        self.assertIn(b"/FontFile2", response.content)
        self.assertIn(b"/DuplexFlipLongEdge", response.content)
        with pdfium.PdfDocument(response.content) as pdf:
            self.assertEqual(len(pdf), 2)
            first, last = pdf[0], pdf[1]
            for actual, expected in zip(first.get_size(), (595.276, 841.89)):
                self.assertAlmostEqual(actual, expected, places=2)
            text = first.get_textpage().get_text_bounded()
            self.assertIn("蹲姿示例", text)
            self.assertLess(text.index("D11"), text.index("G01"))
            self.assertLess(text.index("G01"), text.index("A01"))
            self.assertNotIn("C03", text)
            self.assertNotIn("H01", text)
            last_text = last.get_textpage().get_text_bounded()
            self.assertIn("H01", last_text)
            self.assertIn("行走回眸", last_text)
        for per_page in (6, 9, 12):
            response = self.client.post("/api/render/preview", json=dict(deck, per_page=per_page))
            response.raise_for_status()
            self.assertEqual(Image.open(io.BytesIO(response.content)).size, (1191, 1684))

    def test_print_png(self):
        def verify_png(data):
            with Image.open(io.BytesIO(data)) as image:
                self.assertEqual(image.size, (2481, 3508))
                self.assertAlmostEqual(image.info["dpi"][0], 300, places=2)
                image.verify()

        result = self.client.post("/api/render/png", json=self.deck)
        result.raise_for_status()
        verify_png(result.content)
        multi = dict(self.deck, per_page=6, codes=[f"A0{i}" for i in range(1, 8)])
        result = self.client.post("/api/render/png", json=multi)
        result.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(result.content)) as archive:
            self.assertEqual(archive.namelist(), ["第01页.png", "第02页.png"])
            for entry in archive.namelist():
                verify_png(archive.read(entry))


if __name__ == "__main__":
    unittest.main()
