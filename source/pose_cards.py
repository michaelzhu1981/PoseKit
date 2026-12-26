"""One A4 layout engine for the app, print preview, PDF and PNG."""
import math
import threading
import zipfile
from io import BytesIO

import pypdfium2 as pdfium
from PIL import Image
from reportlab import rl_config
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

if __package__:
    from . import library
else:
    import library

rl_config.useA85 = False
INK, BODY, MUTED, LINE = "#20252D", "#262E35", "#475363", "#C6CCD0"
# ReportLab's font subsets and PDFium must not be used concurrently.
render_lock = threading.Lock()
for key, name, index in (
    ("Song", "Supplemental/Songti.ttc", 0), ("Hei", "STHeiti Medium.ttc", 1),
    ("Body", "STHeiti Light.ttc", 1), ("Num", "Avenir Next.ttc", 0)
):
    pdfmetrics.registerFont(TTFont(key, "/System/Library/Fonts/" + name, subfontIndex=index))


def X(x):
    return x * mm


def Y(y):
    return A4[1] - y * mm


def line(c, x, y, end_x, end_y, color=LINE, weight=.5):
    c.setLineWidth(weight)
    c.setStrokeColor(HexColor(color))
    c.line(X(x), Y(y), X(end_x), Y(end_y))


def check_glyphs(text, font="Body"):
    glyphs = pdfmetrics.getFont(font).face.charToGlyph
    for ch in text:
        if ord(ch) not in glyphs:
            raise library.LibraryError(f"印刷字体不支持「{ch}」，请换用其他文字")


def label(c, x, y, text, width, size=9, font="Body", color=BODY):
    check_glyphs(text, font)
    size = min(size, width * mm / pdfmetrics.stringWidth(text, font, 1))
    c.setFillColor(HexColor(color))
    c.setFont(font, size)
    c.drawString(X(x), Y(y), text)


def art(c, pose, x, y, width, height, preview):
    left, top, right, bottom = pose["box"]
    scale = min(width / (right - left), height / (bottom - top))
    cx, cy = x + width / 2, y + height / 2
    if preview or pose.get("image"):
        w, h = (right - left) * scale, (bottom - top) * scale
        if preview:
            # Screen thumbnails already have the whitespace removed.
            image = ImageReader(BytesIO(pose["thumb"]))
        else:
            # Bound the PDF size for large camera imports. Keep the full file in the library.
            with Image.open(BytesIO(pose["image"])) as source:
                cropped = source.crop(pose["box"])
            cropped.thumbnail((math.ceil(w * 720 / 25.4), math.ceil(h * 720 / 25.4)),
                              Image.Resampling.LANCZOS)
            image = ImageReader(cropped)
        c.drawImage(image, X(cx - w / 2), Y(cy + h / 2), X(w), X(h))
        return
    image = str(library.original(pose["code"]))
    px = cx - (left + right) * scale / 2
    py = cy - (top + bottom) * scale / 2
    w, h = pose["width"] * scale, pose["height"] * scale
    c.saveState()
    clip = c.beginPath()
    clip.rect(X(x - .5), Y(y + height + .5), X(width + 1), X(height + 1))
    c.clipPath(clip, stroke=0)
    c.drawImage(image, X(px), Y(py + h), X(w), X(h))
    c.restoreState()


def icon(c, x, y, kind, color, w=4.05):
    c.saveState()
    c.translate(X(x),Y(y))
    c.scale(w*mm/24,w*mm/24)
    c.setLineWidth(1.75)
    c.setLineJoin(1)
    c.setLineCap(1)
    c.setStrokeColor(HexColor(color))
    c.setFillColor(HexColor(color))
    path=c.beginPath()
    if kind=='eyes':
        path.moveTo(1,0)
        path.curveTo(6.8,9.4,17.2,9.4,23,0)
        path.curveTo(17.2,-9.4,6.8,-9.4,1,0)
        path.close()
        c.drawPath(path)
        c.circle(12,0,3.15,stroke=0,fill=1)
    elif kind=='camera':
        path.moveTo(3.5,5.5)
        path.lineTo(7,5.5)
        path.lineTo(9,8.7)
        path.lineTo(15,8.7)
        path.lineTo(17,5.5)
        path.lineTo(20.5,5.5)
        path.curveTo(22,5.5,22.7,4.8,22.7,3.3)
        path.lineTo(22.7,-6.2)
        path.curveTo(22.7,-7.7,22,-8.4,20.5,-8.4)
        path.lineTo(3.5,-8.4)
        path.curveTo(2,-8.4,1.3,-7.7,1.3,-6.2)
        path.lineTo(1.3,3.3)
        path.curveTo(1.3,4.8,2,5.5,3.5,5.5)
        path.close()
        c.drawPath(path)
        c.circle(12,-1.4,4.05)
    c.restoreState()


def card(c, x, y, w, h, pose, preview):
    _, _, group, color = library.CATEGORIES[pose["category"]]
    line(c, x, y, x, y + h)
    line(c, x + w, y, x + w, y + h)
    line(c, x, y + h, x + w, y + h)
    line(c, x, y, x + w, y, color, 1.1)
    big = w > 70
    zoom = 1.26 if big else 1
    tx = x + (49 if big else 33)
    tw = x + w - tx - 2.4
    art(c, pose, x + 2, y + 3.6, tx - x - 4.4, h - 7.2, preview)

    # Coordinates are proportional to the original 65 mm card.
    def baseline(offset):
        return y + offset * h / 65

    code_width = 12.4 * zoom
    label(c, tx, baseline(9), pose["display_code"], code_width - .6, 14 * zoom, "Num", color)
    label(c, tx + code_width, baseline(8.75), group, tw - code_width, 8.8 * zoom, "Hei", color)
    label(c, tx, baseline(17.1), pose["title"], tw, 14 * zoom, "Song", INK)
    for n, key in enumerate(("step1", "step2", "step3")):
        label(c, tx, baseline(25 + n * 5.6), pose[key], tw, 9.7 * zoom)
    line(c, tx, baseline(41.6), tx + tw - 1, baseline(41.6))
    for n, key in enumerate(("eyes", "camera")):
        cy = baseline(48.1 + n * 7.3)
        icon(c, tx, cy, key, color, 4.15 * zoom)
        label(c, tx + 5.45 * zoom, cy + 1.1 * zoom, pose[key],
              tw - 5.45 * zoom, 8.8 * zoom)


def heading(c, deck, page, pages):
    label(c, 9, 15.45, deck.title, 94, 21.6, "Song", INK)
    icon(c, 108, 13.46, "eyes", MUTED)
    label(c, 113.5, 14.56, "视线", 9, color=MUTED)
    icon(c, 124, 13.46, "camera", MUTED)
    label(c, 129.5, 14.56, "机位", 9, color=MUTED)
    line(c, 141, 11.54, 141, 15.34)
    label(c, 145, 14.56, "左右均以模特自身为准", 36, color=MUTED)
    label(c, 185, 14.65, f"{page:02} / {pages:02}", 16, 10, "Num", MUTED)


def typeset(deck, poses, preview_page=None):
    """Preview and print share all dimensions; only the image resolution differs."""
    stream = BytesIO()
    c = Canvas(stream, pagesize=A4, pdfVersion=(1, 7), pageCompression=1, initialFontName="Body")
    c.setTitle(deck.title)
    c.setAuthor("PoseKit")
    c.setSubject(f"人像摆姿 · {len(deck.codes)} 式")
    c.setViewerPreference("PrintScaling", "None")
    count = deck.per_page
    pages = math.ceil(len(deck.codes) / count)
    if pages > 1:
        c.setViewerPreference("Duplex", "DuplexFlipLongEdge")
    cols = 2 if count == 6 else 3
    rows = count // cols
    width = (192 - (cols - 1) * 3) / cols
    height = (267.5 - (rows - 1) * 2.5) / rows
    for i, pose in enumerate(poses):
        page, slot = divmod(i, count)
        if not slot:
            if page:
                c.showPage()
            heading(c, deck, preview_page or page + 1, pages)
        row, col = divmod(slot, cols)
        card(c, 9 + col * (width + 3), 20.5 + row * (height + 2.5),
             width, height, pose, preview_page is not None)
    c.save()
    return stream.getvalue()


def raster_pages(pdf, dpi=300):
    with pdfium.PdfDocument(pdf) as document:
        for page in document:
            bitmap = page.render(scale=dpi / 72)
            buf = BytesIO()
            bitmap.to_pil().save(buf, format="PNG", dpi=(dpi, dpi), compress_level=3)
            bitmap.close()
            page.close()
            yield buf.getvalue()


def render(deck, kind, page=1):
    with render_lock:
        codes = deck.codes
        if kind == "preview":
            codes = codes[(page - 1) * deck.per_page:page * deck.per_page]
            if not codes:
                raise library.LibraryError("页码超出范围")
        with library.connect() as db:
            poses = library.print_poses(db, codes, preview=kind == "preview")
            pdf = typeset(deck, poses, page if kind == "preview" else None)
        if kind == "preview":
            return next(raster_pages(pdf, 144)), "png"
        if kind == "pdf":
            return pdf, "pdf"
        if len(codes) <= deck.per_page:
            return next(raster_pages(pdf)), "png"
        buf = BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            for i, png in enumerate(raster_pages(pdf), start=1):
                archive.writestr(f"第{i:02}页.png", png)
        return buf.getvalue(), "zip"


if __name__ == "__main__":
    library.initialize()
    with library.connect() as db:
        codes = [p["code"] for p in library.list_poses(db)]
    if not codes:
        raise SystemExit("资产库为空，请先添加姿势")
    deck = library.Deck(title="人像摆姿速查卡", per_page=12, codes=codes)
    pdf, _ = render(deck, "pdf")
    out = library.ROOT / "output"
    for folder in ("pdf", "png"):
        (out / folder).mkdir(exist_ok=True, parents=True)
    stem = f"{deck.title}-资产库-{len(codes)}式"
    (out / f"pdf/{stem}.pdf").write_bytes(pdf)
    for i, png in enumerate(raster_pages(pdf), start=1):
        (out / f"png/{stem}-第{i:02}页.png").write_bytes(png)
    print(out / f"pdf/{stem}.pdf")
