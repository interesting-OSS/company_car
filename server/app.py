import os, re, time, json, hashlib, threading
from pathlib import Path
from flask import Flask, jsonify, request, send_from_directory, Response
from sqlalchemy import select
import fleet, auth, photos
from fleet import check, Problem
from store import Store, meta, photos as photo_table

BASE = Path(__file__).resolve().parent.parent


def create_app(root=None):
    origin = os.getenv("PUBLIC_ORIGIN", "").rstrip("/")
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(:\d+)?", origin):
        raise RuntimeError("PUBLIC_ORIGIN 须为实际 HTTPS 域名，不含路径")
    store = Store(root or os.environ["FLEET_DATA"])
    web = BASE / "frontend/dist/build/h5"
    app = Flask(__name__, static_folder=None)
    app.config.update(
        MAX_CONTENT_LENGTH=26 * 1024 * 1024,
        MAX_FORM_PARTS=6,
        MAX_FORM_MEMORY_SIZE=512 * 1024,
    )
    app.extensions["fleet_store"] = store
    auth.install(app, store)

    @app.before_request
    def policy():
        check(request.host == origin.split("//")[1], "域名不匹配", 403)
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            check(
                request.headers.get("X-Fleet-Web") == "1"
                and request.headers.get("Origin") == origin,
                "来源异常，请从系统网页重新进入",
                403,
            )
            if not (
                request.path == "/api/action"
                and request.mimetype == "multipart/form-data"
            ):
                request.max_content_length = 64 * 1024
                check(request.is_json, "请求格式错误", 415)

    @app.after_request
    def headers(r):
        r.headers.update(
            {
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "no-referrer",
                "Cache-Control": "private, no-store",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; object-src 'none'; form-action 'self'",
            }
        )
        return r

    @app.errorhandler(Problem)
    def problem(e):
        return jsonify(error=e.message), e.status

    @app.errorhandler(413)
    def large(e):
        return jsonify(error="文件过大，每张照片限 8 MB，最多 3 张"), 413

    @app.errorhandler(500)
    def failure(e):
        return jsonify(error="服务暂时不可用，请刷新核对后重试"), 500

    @app.get("/")
    def index():
        return send_from_directory(web, "index.html")

    @app.get("/<path:path>")
    def asset(path):
        check(path.startswith(("assets/", "static/")), "文件不存在", 404)
        return send_from_directory(web, path)

    @app.get("/healthz")
    def health():
        with store.transaction() as c:
            c.execute(select(meta.c.id)).one()
        ok = (web / "index.html").is_file() and os.access(store.folder, os.W_OK)
        return jsonify(ok=ok), 200 if ok else 503

    @app.get("/api/state")
    def state():
        with store.transaction(True) as c:
            u = auth.identity(c, allow_rotate=True)
            me = auth.visible(u)
            if me["rotate"]:
                return jsonify(me=me)
            admin = u["role"] == "admin"
            # Persist the time transitions before projecting role-specific fields.
            with store.fleet(c, True) as db:
                now = int(time.time())
                fleet.process_due(db, now)
            if "start" in request.args:
                a, b = (fleet.timestamp(request.args, k) for k in ("start", "end"))
                check(a < b, "请确认起止时间")
                free = fleet.available(db, a, b, now)
                return jsonify(count=len(free), free=free if admin else [])
            rows = []
            for item in db["bookings"]:
                if not admin and item["user"] != u["id"]:
                    continue
                item["stage"] = fleet.stage(item, now)
                for unit in item["units"]:
                    if (
                        unit["state"] == "assigned"
                        and now >= fleet.pickup_time(item, unit) + 3600
                    ):
                        unit["latePickup"] = True
                rows.append(item)
            alerts = [
                dict(
                    id=n["id"],
                    text=n["text"],
                    booking=n["booking"],
                    at=n["at"],
                    seen=u["id"] in n["read"],
                )
                for n in db["notices"]
                if n["audience"] == ("admin" if admin else u["id"])
            ]
            result = dict(
                now=now,
                me=me,
                bookings=rows,
                notices=alerts,
                items=fleet.ITEMS,
                count=len(fleet.available(db, now, now + 1, now)),
            )
            if admin:
                busy = fleet.conflicts(db, now, now + 1, now)
                result.update(
                    cars=[
                        dict(car, busy=busy.get(car["id"]))
                        for car in db["cars"]
                        if not car.get("removed")
                    ],
                    kinds=fleet.CAR_TYPES,
                    conditions=fleet.CONDITIONS,
                )
            else:
                for b in rows:
                    for unit in b["units"]:
                        unit.pop("plate", None)
                        unit.pop("car", None)
                        unit.pop("changes", None)
            return jsonify(result)

    @app.get("/api/photo/<key>")
    def photo(key):
        check(re.fullmatch("[a-f0-9]{32}", key), "照片不存在", 404)
        with store.transaction() as c:
            u = auth.identity(c)
            row = (
                c.execute(select(photo_table).where(photo_table.c.id == key))
                .mappings()
                .first()
            )
            check(
                row and (row["owner"] == u["id"] or u["role"] == "admin"),
                "照片不存在",
                404,
            )
            path = store.folder / (key + ".jpg")
            check(path.is_file(), "照片文件缺失，请联系管理员", 404)
            raw = path.read_bytes()
            check(hashlib.sha256(raw).hexdigest() == row["sha256"], "照片校验失败", 503)
            return Response(raw, mimetype="image/jpeg")

    @app.post("/api/action")
    def action():
        images = []
        if request.mimetype == "multipart/form-data":
            with store.transaction() as c:
                u = auth.identity(c)
                check(u["role"] == "user", "请由用车人还车", 403)
            try:
                data = json.loads(request.form.get("data", ""))
            except (ValueError, RecursionError):
                raise Problem("还车信息格式错误")
            check(
                isinstance(data, dict) and data.get("op") == "return",
                "只允许还车上传照片",
            )
            images = photos.decode(request.files.getlist("photos"))
        else:
            data = request.get_json(silent=True)
        check(
            isinstance(data, dict) and isinstance(data.get("op"), str), "操作内容不正确"
        )
        op = data["op"]
        written = []
        bid = None
        try:
            with store.transaction(True) as c:
                u = auth.identity(c)
                admin = u["role"] == "admin"
                with store.fleet(c, True) as db:
                    now = int(time.time())
                    fleet.process_due(db, now)
                    if op == "read":
                        ids = data.get("ids")
                        check(
                            isinstance(ids, list)
                            and len(ids) <= 200
                            and all(isinstance(k, str) for k in ids),
                            "消息列表无效",
                        )
                        for n in db["notices"]:
                            if (
                                n["audience"] == ("admin" if admin else u["id"])
                                and n["id"] in ids
                                and u["id"] not in n["read"]
                            ):
                                n["read"].append(u["id"])
                    elif op in ("create", "edit", "remove"):
                        check(admin, "仅管理员可以维护车辆", 403)
                        fleet.edit_car(db, data, now, u["name"])
                    else:
                        ids = (
                            photos.save(c, store.folder, u["id"], images, written)
                            if images
                            else None
                        )
                        b = fleet.perform(db, u["id"], u, data, now, ids)
                        bid = b["id"]
        except Exception:
            for path in written:
                path.unlink(missing_ok=True)
            raise
        return jsonify(ok=True, id=bid)

    return app


def sweep(app):
    store = app.extensions["fleet_store"]
    with store.transaction(True) as c, store.fleet(c, True) as db:
        fleet.process_due(db, int(time.time()))


def start_timer(app):
    # The DB write lock and persisted flags also protect overlapping worker restarts.
    stop = threading.Event()

    def loop():
        while not stop.is_set():
            try:
                sweep(app)
            except Exception:
                app.logger.exception("取车提醒和过期检查失败，将在下一分钟重试")
            stop.wait(60)

    threading.Thread(target=loop, name="fleet-pickup", daemon=True).start()
    return stop


def serve_app():
    app = create_app()
    start_timer(app)
    return app
