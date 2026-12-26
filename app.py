"""Run locally with python3 app.py [--open]."""
import sys
import threading
import webbrowser
from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import quote

import uvicorn
from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from source import library as lib
from source.pose_cards import check_glyphs, render

URL = "http://127.0.0.1:8765"


@asynccontextmanager
async def lifespan(app):
    lib.initialize()
    if __name__ == "__main__" and "--open" in sys.argv:
        threading.Timer(.5, webbrowser.open, args=(URL,)).start()
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


@app.middleware("http")
async def local_requests(request: Request, call_next):
    if request.method not in ("GET", "HEAD") and request.headers.get("X-PoseKit") != "1":
        return JSONResponse({"detail": "请在本地应用中操作"}, status_code=403)
    if int(request.headers.get("content-length", 0)) > 21 * 1024 * 1024:
        return JSONResponse({"detail": "文件过大，请上传 20 MB 以内的图片"}, status_code=413)
    return await call_next(request)


@app.exception_handler(lib.LibraryError)
async def library_error(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.exception_handler(RequestValidationError)
async def input_error(request, exc):
    return JSONResponse({"detail": "请检查标题、姿势数量、排版和页码"}, status_code=422)


@app.get("/api/library")
def library():
    with lib.connect() as db:
        db.execute("BEGIN")
        return {
            "categories": [{"id": key, "prefix": prefix, "name": name, "color": color}
                           for key, (prefix, name, _, color) in lib.CATEGORIES.items()],
            "poses": lib.list_poses(db),
            "decks": lib.list_decks(db),
        }


@app.get("/api/poses/{code}/image")
def image(code: str, thumb: bool = False):
    column = "thumb" if thumb else "image"
    with lib.connect() as db:
        result = db.execute(f"SELECT {column} FROM poses WHERE code=?", (code,)).fetchone()
    if not result:
        raise HTTPException(404, "未找到图片")
    headers = {"Cache-Control": "private, max-age=86400"}
    if not result[0]:
        return FileResponse(lib.original(code), media_type="image/png", headers=headers)
    return Response(result[0], media_type="image/webp" if thumb else "image/png", headers=headers)


def parse_pose(fields: str, image: UploadFile | None):
    try:
        pose = lib.PoseFields.model_validate_json(fields)
    except ValidationError as exc:
        raise lib.LibraryError("请填写分类、名称和全部口令，并检查长度") from exc
    for key, value in pose.model_dump().items():
        check_glyphs(value, "Song" if key == "title" else "Body")
    if not image:
        return pose, None
    if image.size and image.size > 20 * 1024 * 1024:
        raise lib.LibraryError("请上传 20 MB 以内的图片")
    return pose, lib.prepare_image(image.file.read())


@app.post("/api/poses")
def create_pose(fields: str = Form(), image: UploadFile = File()):
    pose, picture = parse_pose(fields, image)
    with lib.connect() as db:
        return {"code": lib.insert_pose(db, pose, picture)}


@app.put("/api/poses/{code}")
def update_pose(code: str, fields: str = Form(), image: UploadFile | None = File(None)):
    pose, picture = parse_pose(fields, image)
    data = {**pose.model_dump(), **(picture or {})}
    # Keys come only from the validated model and prepare_image.
    changes = ", ".join(f"{key}=:{key}" for key in data)
    if picture:
        changes += ", version=version+1"
    with lib.connect() as db:
        if not db.execute(f"UPDATE poses SET {changes} WHERE code=:code", dict(data, code=code)).rowcount:
            raise HTTPException(404, "未找到姿势")
        lib.assign_number(db, code, pose.category)
    return {"code": code}


@app.put("/api/poses/{code}/favorite")
def set_favorite(code: str, value: bool):
    with lib.connect() as db:
        if not db.execute("UPDATE poses SET favorite=? WHERE code=?", (value, code)).rowcount:
            raise HTTPException(404, "未找到姿势")
    return {"favorite": value}


@app.delete("/api/poses/{code}", status_code=204)
def delete_pose(code: str):
    with lib.connect() as db:
        lib.delete_pose(db, code)


@app.post("/api/decks")
@app.put("/api/decks/{deck_id}")
def save_deck(deck: lib.Deck, deck_id: int | None = None):
    check_glyphs(deck.title, "Song")
    with lib.connect() as db:
        return {"id": lib.save_deck(db, deck, deck_id)}


@app.delete("/api/decks/{deck_id}", status_code=204)
def delete_deck(deck_id: int):
    with lib.connect() as db:
        if not db.execute("DELETE FROM decks WHERE id=?", (deck_id,)).rowcount:
            raise HTTPException(404, "未找到速查卡")


@app.post("/api/render/{kind}")
def export(deck: lib.Deck, kind: Literal["pdf", "png", "preview"], page: int = Query(1, ge=1)):
    content, ext = render(deck, kind, page)
    mime = {"png": "image/png", "pdf": "application/pdf", "zip": "application/zip"}
    headers = {"Cache-Control": "no-store"}
    if kind != "preview":
        filename = quote(f"{deck.title}-{len(deck.codes)}式.{ext}", safe="")
        headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{filename}"
    return Response(content, media_type=mime[ext], headers=headers)


app.mount("/", StaticFiles(directory=lib.ROOT / "web", html=True), name="web")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8765)
