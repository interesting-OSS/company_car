"""工号账号、可撤销会话与管理员操作。"""

import hashlib, re, secrets, time, threading
from collections import deque
from flask import request, jsonify
from sqlalchemy import select, delete, update, insert
from werkzeug.security import generate_password_hash, check_password_hash
from store import accounts as users, sessions
from fleet import check, string

COOKIE = "fleet_session"


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def visible(u):
    return {
        k: u[k] for k in ("id", "staff", "name", "dept", "role", "active", "rotate")
    }


def password(d):
    p = d.get("password")
    check(
        isinstance(p, str)
        and 12 <= len(p) <= 128
        and p.strip() == p
        and not p.isdigit(),
        "密码需 12 至 128 位，不可纯数字或首尾带空格",
    )
    return generate_password_hash(p, method="scrypt:32768:8:3")


def add(c, d, rotate=True, uid=None):
    staff = string(d, "staff", "工号", 32).upper()
    check(
        re.fullmatch(r"[A-Z0-9][A-Z0-9._-]{0,31}", staff),
        "工号仅支持字母、数字、点、横线和下划线",
    )
    check(d.get("role") in ("user", "admin"), "请选择角色")
    check(
        not c.scalar(select(users.c.id).where(users.c.staff == staff)),
        "工号已存在",
        409,
    )
    c.execute(
        insert(users).values(
            id=uid or secrets.token_hex(16),
            staff=staff,
            password=password(d),
            name=string(d, "name", "姓名", 40),
            dept=string(d, "dept", "部门", 60),
            role=d["role"],
            active=1,
            rotate=int(rotate),
        )
    )


def token():
    return digest(request.cookies.get(COOKIE, ""))


def identity(c, admin=False, allow_rotate=False):
    u = (
        c.execute(
            select(users)
            .join(sessions, users.c.id == sessions.c.user)
            .where(
                sessions.c.digest == token(),
                sessions.c.expires > time.time(),
                users.c.active == 1,
            )
        )
        .mappings()
        .first()
    )
    check(u, "请重新登录", 401)
    check(not admin or u["role"] == "admin", "仅管理员可以操作", 403)
    check(allow_rotate or not u["rotate"], "请先修改初始密码", 403)
    return u


def install(app, store):
    attempts = deque()
    lock = threading.Lock()

    # Single Gunicorn worker in the supplied deployment. Gateway limits apply separately.
    def limit(key):
        now = time.monotonic()
        with lock:
            while attempts and attempts[0][0] < now - 300:
                attempts.popleft()
            check(
                len(attempts) < 1500 and sum(v == key for _, v in attempts) < 15,
                "尝试次数过多，请稍后重试",
                429,
            )
            attempts.append((now, key))

    dummy = generate_password_hash(secrets.token_hex(32), method="scrypt:32768:8:3")

    @app.post("/api/login")
    def login():
        d = request.get_json(silent=True)
        check(isinstance(d, dict), "请求格式错误")
        staff = string(d, "staff", "工号", 32).upper()
        p = d.get("password")
        check(isinstance(p, str) and 1 <= len(p) <= 128, "请输入密码")
        key = digest("login/" + staff)
        limit(key)
        with store.transaction() as c:
            row = (
                c.execute(select(users).where(users.c.staff == staff))
                .mappings()
                .first()
            )
        ok = check_password_hash(row["password"] if row else dummy, p)
        check(ok and row and row["active"], "工号或密码错误，或账号已停用", 401)
        raw = secrets.token_urlsafe(32)
        with store.transaction(True) as c:
            u = c.execute(select(users).where(users.c.id == row["id"])).mappings().one()
            check(
                u["active"] and u["password"] == row["password"],
                "账号状态已更新，请重新登录",
                401,
            )
            c.execute(delete(sessions).where(sessions.c.expires <= time.time()))
            c.execute(delete(sessions).where(sessions.c.digest == token()))
            c.execute(
                insert(sessions).values(
                    user=u["id"], digest=digest(raw), expires=int(time.time()) + 28800
                )
            )
        with lock:
            attempts_copy = [i for i in attempts if i[1] != key]
            attempts.clear()
            attempts.extend(attempts_copy)
        response = jsonify(me=visible(u))
        response.set_cookie(
            COOKIE,
            raw,
            httponly=True,
            samesite="Lax",
            secure=True,
            max_age=28800,
        )
        return response

    @app.post("/api/logout")
    def logout():
        with store.transaction(True) as c:
            c.execute(delete(sessions).where(sessions.c.digest == token()))
        r = jsonify(ok=True)
        r.delete_cookie(COOKIE, secure=True, httponly=True, samesite="Lax")
        return r

    @app.get("/api/accounts")
    def people():
        with store.transaction() as c:
            identity(c, admin=True)
            return jsonify(
                people=[
                    visible(u)
                    for u in c.execute(select(users).order_by(users.c.staff)).mappings()
                ]
            )

    @app.post("/api/accounts")
    def manage():
        d = request.get_json(silent=True)
        check(isinstance(d, dict), "请求格式错误")
        op = d.get("op")
        with store.transaction(True) as c:
            me = identity(c, admin=op != "password", allow_rotate=op == "password")
            if op == "add":
                add(c, d)
                return jsonify(ok=True)
            uid = me["id"] if op == "password" else string(d, "id", "账号", 40)
            if op == "password":
                limit("change/" + uid)
                old = d.get("old")
                check(
                    isinstance(old, str)
                    and len(old) <= 128
                    and check_password_hash(me["password"], old),
                    "原密码错误",
                )
                check(old != d.get("password"), "新密码与原密码不能相同")
                values = dict(password=password(d), rotate=0)
            else:
                check(uid != me["id"], "不能修改自己的账号状态或重置自己的密码")
                check(
                    c.scalar(select(users.c.id).where(users.c.id == uid)),
                    "未找到账户",
                    404,
                )
                check(op in ("reset", "enable", "disable"), "未知操作")
                values = (
                    dict(password=password(d), rotate=1)
                    if op == "reset"
                    else dict(active=int(op == "enable"))
                )
            c.execute(update(users).where(users.c.id == uid).values(**values))
            c.execute(delete(sessions).where(sessions.c.user == uid))
        return jsonify(ok=True)
