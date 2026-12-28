"""Local pose library. Source illustrations are immutable; imports live in SQLite."""
import json
import sqlite3
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Annotated, Literal

from PIL import Image, ImageChops, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

ROOT = Path(__file__).resolve().parents[1]
DATABASE = ROOT / "data/library.sqlite3"

# The internal code identifies the image and deck references, not the printed number.
# Prefix, display name, print label and accent.
CATEGORIES = {
    "standing": ("A", "站姿", "站姿", "#B95068"),
    "sitting": ("B", "坐姿", "坐姿", "#3975B1"),
    "leaning": ("C", "靠墙、倚靠栏杆", "靠墙倚栏", "#237F74"),
    "squatting": ("D", "蹲姿", "蹲姿", "#95633C"),
    "kneeling": ("E", "跪姿", "跪姿", "#9D5189"),
    "lying": ("F", "躺姿、侧卧", "躺姿侧卧", "#507FAB"),
    "motion": ("G", "行走、动态抓拍", "行走动态", "#B56633"),
    "back": ("H", "回头、背影", "回头背影", "#7856A6"),
    "table": ("I", "趴在桌面", "趴在桌面", "#986246"),
    "stairs": ("J", "借助楼梯、台阶", "楼梯台阶", "#377C91"),
    "props": ("K", "与道具互动", "道具互动", "#977029"),
    "other": ("L", "其他", "其他", "#586374"),
}
CATEGORY_BY_PREFIX = {values[0]: key for key, values in CATEGORIES.items()}


class Fields(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", strict=True)

    @field_validator("*", mode="after")
    @classmethod
    def printable(cls, value):
        if isinstance(value, str) and not value.isprintable():
            raise ValueError("请使用单行可打印文字")
        return value


class PoseFields(Fields):
    title: str = Field(min_length=1, max_length=10)
    category: str
    step1: str = Field(min_length=1, max_length=12)
    step2: str = Field(min_length=1, max_length=12)
    step3: str = Field(min_length=1, max_length=12)
    eyes: str = Field(min_length=1, max_length=10)
    camera: str = Field(min_length=1, max_length=10)

    @field_validator("category")
    @classmethod
    def known_category(cls, value):
        if value not in CATEGORIES:
            raise ValueError("请选择有效分类")
        return value


class Deck(Fields):
    title: str = Field(min_length=1, max_length=28)
    per_page: Literal[6, 9, 12]
    codes: list[Annotated[str, StringConstraints(pattern=r"^[A-Z][0-9]{2,8}$")]] = Field(
        min_length=1, max_length=160
    )

    @field_validator("codes")
    @classmethod
    def unique_codes(cls, codes):
        if len(set(codes)) != len(codes):
            raise ValueError("速查卡内的姿势不能重复")
        return codes


class LibraryError(ValueError):
    pass


def original(code):
    return ROOT / "assets/poses" / f"{code}.png"


def prepare_image(raw, *, seed=False):
    """Keep the full print image. Measure blank margins for optical centering."""
    try:
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as src:
            if src.width * src.height > 24_000_000 or max(src.size) > 12000:
                raise LibraryError("图片不能超过 2400 万像素，长边不能超过 12000 像素")
            if getattr(src, "is_animated", False):
                raise LibraryError("请上传静态图片")
            oriented = ImageOps.exif_transpose(src)
            if oriented.has_transparency_data:
                rgba = oriented.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            else:
                image = oriented.convert("RGB")
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError, SyntaxError) as exc:
        raise LibraryError("无法读取图片，请使用有效的 PNG、JPEG 或 WebP") from exc

    r, g, b = image.split()
    mask = ImageChops.darker(ImageChops.darker(r, g), b).point(
        lambda pixel: 255 if pixel < (212 if seed else 249) else 0
    )
    box = mask.getbbox()
    if not box:
        raise LibraryError("未检测到图像内容，请检查图片")
    preview = image.crop(box)
    preview.thumbnail((480, 560), Image.Resampling.LANCZOS)
    thumb = BytesIO()
    preview.save(thumb, format="WEBP", quality=92)
    full = BytesIO()
    if not seed:
        image.save(full, format="PNG")
    return dict(image=None if seed else full.getvalue(), thumb=thumb.getvalue(),
                width=image.width, height=image.height, box=json.dumps(box))


@contextmanager
def connect():
    db = sqlite3.connect(DATABASE, timeout=15)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def insert_pose(db, fields, picture, code=None):
    values = {**fields.model_dump(), **picture, "code": code}
    row_id = db.execute("""
        INSERT INTO poses(code,title,category,step1,step2,step3,eyes,camera,
                          image,thumb,width,height,box)
        VALUES(:code,:title,:category,:step1,:step2,:step3,:eyes,:camera,
               :image,:thumb,:width,:height,:box)
    """, values).lastrowid
    if not code:
        code = f"P{row_id:03d}"
        db.execute("UPDATE poses SET code=? WHERE id=?", (code, row_id))
        assign_number(db, code, fields.category)
    return code


def _illustrations(filename):
    for line in (ROOT / "source" / filename).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        number, code, title, step1, step2, step3, eyes, camera = line.split()
        category = CATEGORY_BY_PREFIX[number[0]]
        fields = PoseFields(title=title, category=category, step1=step1, step2=step2,
                            step3=step3, eyes=eyes, camera=camera)
        yield code, fields, int(number[1:])


def _add_illustrations(db, filename, *, numbered=False):
    codes = []
    for code, fields, _ in _illustrations(filename):
        insert_pose(db, fields, prepare_image(original(code).read_bytes(), seed=True), code)
        if numbered:
            # Existing libraries may have assigned the next print number to a personal pose.
            assign_number(db, code, fields.category)
        codes.append(code)
    return codes


def assign_number(db, code, category):
    # Called inside the pose write transaction. Returning to a category restores its number.
    db.execute("""
        INSERT INTO pose_numbers(code, category, serial)
        SELECT ?, ?, COALESCE(MAX(serial), 0) + 1 FROM pose_numbers WHERE category=?
        ON CONFLICT(code, category) DO NOTHING
    """, (code, category, category))


def _install_numbers(db):
    # Reserve even deleted or recategorized originals so printed references never shift.
    db.execute("""
        CREATE TABLE pose_numbers(
            code TEXT NOT NULL, category TEXT NOT NULL, serial INTEGER NOT NULL CHECK(serial > 0),
            PRIMARY KEY(code, category), UNIQUE(category, serial)
        )
    """)
    for filename in ("poses.txt", "poses-v2.txt"):
        db.executemany("INSERT INTO pose_numbers(code, category, serial) VALUES(?,?,?)",
                       ((code, fields.category, serial) for code, fields, serial in _illustrations(filename)))
    for row in db.execute("SELECT code, category FROM poses ORDER BY id"):
        assign_number(db, row["code"], row["category"])


def _numbered_pose(row):
    pose = dict(row, box=json.loads(row["box"]))
    pose["display_code"] = f"{CATEGORIES[row['category']][0]}{pose.pop('serial'):02d}"
    return pose


def _refresh_portraits(db, version):
    # Only replace individual cues that still match the old print edition.
    previous = {
        "A11": "侧步扶腿 往右跨一步 弯右膝扶住大腿 左手叉腰 望向左侧 正面腰高平拍",
        "A12": "迎风展臂 双脚分开站稳 张开双臂 掌心向前 仰头闭眼笑 正面略仰拍",
        "C06": "插兜背影 背对镜头站好 双手插进后兜 左脚向侧面点地 平视正前方 正后方平拍",
        "D01": "分膝低蹲 分开双脚蹲下 双肘搭在膝上 两手自然垂下 看镜头浅笑 正面略俯拍",
        "D03": "侧蹲点地 屈膝蹲下 右脚向外伸 右手指尖点地 低头看指尖 斜前方略俯拍",
        "D15": "倚墙枕腕 右侧靠墙站 右臂屈起贴墙 头轻靠右手腕 低头看脚边 正面平拍",
        "D18": "转身甩发 右脚站稳 左脚点地转身 双臂顺势摆动 笑看右侧 斜前方连拍",
    }
    sources = list(_illustrations("poses.txt"))
    if version >= 2:
        sources.extend(_illustrations("poses-v2.txt"))
    _refresh_illustrations(db, sources, previous)


def _refresh_illustrations(db, sources, previous):
    cues = ("title", "step1", "step2", "step3", "eyes", "camera")
    for code, fields, _ in sources:
        if code not in previous:
            continue
        row = db.execute("SELECT * FROM poses WHERE code=? AND image IS NULL", (code,)).fetchone()
        if row is None:  # Deleted or replaced with a personal photo.
            continue
        data = prepare_image(original(code).read_bytes(), seed=True)
        for key, old in zip(cues, previous[code].split(), strict=True):
            data[key] = getattr(fields, key) if row[key] == old else row[key]
        if any(row[key] != value for key, value in data.items()):
            db.execute("""
                UPDATE poses SET title=:title, step1=:step1, step2=:step2, step3=:step3,
                    eyes=:eyes, camera=:camera, thumb=:thumb, width=:width, height=:height,
                    box=:box, version=version+1 WHERE code=:code
            """, dict(data, code=code))


def initialize():
    """Install each collection once, in the same transaction as its deck and version."""
    DATABASE.parent.mkdir(parents=True, exist_ok=True)
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            _create_original_library(db)
        if version < 2:
            codes = _add_illustrations(db, "poses-v2.txt")
            save_deck(db, Deck(title="人像摆姿速查卡 · 场景篇", per_page=12, codes=codes))
        if 0 < version < 3:
            _refresh_portraits(db, version)
        if version < 4:
            _install_numbers(db)
        if version < 5:
            codes = _add_illustrations(db, "poses-v3.txt", numbered=True)
            save_deck(db, Deck(title="人像摆姿速查卡 · 经典篇", per_page=12, codes=codes))
        if version < 6:
            codes = _add_illustrations(db, "poses-v4.txt", numbered=True)
            save_deck(db, Deck(title="人像摆姿速查卡 · 线条篇", per_page=12, codes=codes))
        if version < 7:
            codes = _add_illustrations(db, "poses-v5.txt", numbered=True)
            save_deck(db, Deck(title="人像摆姿速查卡 · 线条篇补充", per_page=9, codes=codes))
        if 5 <= version < 8:
            _refresh_illustrations(db, _illustrations("poses-v3.txt"), {
                "N19": "分膝搭肘 分脚蹲低 双肘分别搭在膝上 双手在膝间轻握 抬眼看镜头 正面略俯拍",
                "N23": "低蹲摊手 两脚错开蹲下 左手搭在左膝上 右手掌心朝上前伸 顺着手望出去 斜前方略俯拍",
            })
        if 5 <= version < 9:
            _refresh_illustrations(db, _illustrations("poses-v3.txt"), {
                "N20": "蹲姿伸腿 屈右腿蹲低 左腿前伸脚跟落地 双手搭在右膝上 转脸看镜头 侧前方低机位",
            })
        if 5 <= version < 11:
            old_walk = ("提袋浅笑 左手提购物袋 交叉迈小步 右手指尖轻触嘴角 看向左侧浅笑 正前方跟拍"
                        if version == 10 else
                        "提袋掩笑 左手提购物袋 交叉迈小步 右手轻掩嘴 低头笑起来 正前方跟拍")
            _refresh_illustrations(db, _illustrations("poses-v3.txt"), {"N45": old_walk})
        if 5 <= version < 12:
            _refresh_illustrations(db, _illustrations("poses-v3.txt"), {
                "N42": "插兜阔步 双手插进前兜 挺胸向前迈大步 前脚跟先落地 平视前方 侧面低位连拍",
            })
        if 5 <= version < 13:
            _refresh_illustrations(db, _illustrations("poses-v3.txt"), {
                "N18": "贴墙举掌 背贴墙分脚站 两肘向外抬平 双手在耳旁贴墙 望向左侧 正面平拍",
            })
        if version < 13:
            db.execute("PRAGMA user_version=13")


def _create_original_library(db):
    db.execute("""
        CREATE TABLE poses(
            id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT UNIQUE,
            title TEXT NOT NULL, category TEXT NOT NULL,
            step1 TEXT NOT NULL, step2 TEXT NOT NULL, step3 TEXT NOT NULL,
            eyes TEXT NOT NULL, camera TEXT NOT NULL,
            favorite INTEGER NOT NULL DEFAULT 0, version INTEGER NOT NULL DEFAULT 1,
            width INTEGER NOT NULL, height INTEGER NOT NULL, box TEXT NOT NULL,
            thumb BLOB NOT NULL, image BLOB
        )
    """)
    db.execute("""
        CREATE TABLE decks(
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            per_page INTEGER NOT NULL, codes TEXT NOT NULL
        )
    """)
    codes = _add_illustrations(db, "poses.txt")
    save_deck(db, Deck(title="人像摆姿速查卡", per_page=12, codes=codes))
    save_deck(db, Deck(title="日常人像速查卡", per_page=6,
                       codes=["A01", "A06", "B01", "B03", "C02", "C05"]))


def list_poses(db):
    rows = db.execute("""
        SELECT code,title,category,step1,step2,step3,eyes,camera,favorite,version,
               width,height,box,serial FROM poses JOIN pose_numbers USING(code,category) ORDER BY id
    """)
    return [dict(_numbered_pose(row), favorite=bool(row["favorite"])) for row in rows]


def list_decks(db):
    return [dict(row, codes=json.loads(row["codes"]))
            for row in db.execute("SELECT * FROM decks ORDER BY id DESC")]


def check_codes(db, codes):
    known = {row[0] for row in db.execute("SELECT code FROM poses")}
    if not set(codes) <= known:
        raise LibraryError("部分姿势已不在资产库中，请刷新页面后重试")


def save_deck(db, deck, deck_id=None):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    check_codes(db, deck.codes)
    values = (deck.title, deck.per_page, json.dumps(deck.codes))
    if deck_id is None:
        return db.execute("INSERT INTO decks(title,per_page,codes) VALUES(?,?,?)", values).lastrowid
    changed = db.execute("UPDATE decks SET title=?,per_page=?,codes=? WHERE id=?",
                         (*values, deck_id))
    if not changed.rowcount:
        raise LibraryError("未找到速查卡，请另存为新卡")
    return deck_id


def delete_pose(db, code):
    if not db.execute("DELETE FROM poses WHERE code=?", (code,)).rowcount:
        raise LibraryError("未找到姿势")
    for deck in list_decks(db):
        if code not in deck["codes"]:
            continue
        deck["codes"].remove(code)
        if deck["codes"]:
            db.execute("UPDATE decks SET codes=? WHERE id=?", (json.dumps(deck["codes"]), deck["id"]))
        else:
            db.execute("DELETE FROM decks WHERE id=?", (deck["id"],))


def print_poses(db, codes, *, preview=False):
    """Read one image at a time from the same snapshot, in the user's order."""
    db.execute("BEGIN")
    check_codes(db, codes)
    image_column = "thumb" if preview else "image"
    for code in codes:
        row = db.execute(f"""
            SELECT code,title,category,step1,step2,step3,eyes,camera,
                   width,height,box,serial,{image_column}
            FROM poses JOIN pose_numbers USING(code,category) WHERE code=?
        """, (code,)).fetchone()
        yield _numbered_pose(row)
