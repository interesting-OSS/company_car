"""车辆调度的业务规则。时间为 Unix 秒，预约区间含起点不含终点。"""

import re
import uuid


CAR_TYPES = ["轿车", "SUV", "MPV", "商务车", "其他"]
CONDITIONS = ["正常", "待检查", "维修中", "停用"]
ITEMS = ["违章", "疑似违章", "罚单", "碰撞或刮蹭", "异响", "其他异常"]


class Problem(Exception):
    def __init__(self, message, status=400):
        self.message, self.status = message, status
        super().__init__(message)


def check(ok, message, status=400):
    if not ok:
        raise Problem(message, status)


def uid():
    return uuid.uuid4().hex[:16]


def string(data, key, label, limit=100, required=True):
    value = data.get(key, "")
    check(isinstance(value, str), f"{label}格式不正确")
    value = value.strip()
    check(not required or value, f"请填写{label}")
    check(len(value) <= limit, f"{label}不能超过{limit}个字符")
    return value


def number(data, key, label, up=9999):
    v = data.get(key)
    check(
        isinstance(v, (int, str))
        and re.fullmatch(r"[1-9][0-9]{0,10}", str(v))
        and int(v) <= up,
        f"{label}应为 1 至 {up} 的整数",
    )
    return int(v)


def timestamp(data, key):
    value = number(data, key, "时间", 4102444800)
    check(value >= 1000000000, "日期不正确")
    return value


def find(rows, key):
    row = next((x for x in rows if x["id"] == key), None)
    check(row is not None, "没有找到这条记录", 404)
    return row


def notify(state, audience, b, message, now):
    state["notices"].insert(
        0,
        dict(
            id=uid(),
            audience=audience,
            booking=b["id"],
            text=f"{b['code']} · {message}",
            at=now,
            read=[],
        ),
    )


def record(b, actor, text, now):
    b["log"].insert(0, dict(actor=actor, text=text, at=now))
    b["version"] += 1


UNPICKED = ("assigned", "redispatch")
OCCUPYING = ("assigned", "out", "checking")


def pickup_time(b, u):
    return u.get("pickup", b.get("pickup", b["start"]))


def process_due(db, now):
    """在业务写锁内执行。提醒标志跟随每一次派车，过期状态以车辆为准。"""
    for b in db["bookings"]:
        if b["state"] != "allocated":
            continue
        waiting = [u for u in b["units"] if u["state"] in UNPICKED]
        if not waiting:
            continue
        if now >= b["end"]:
            for u in waiting:
                u.update(state="expired", expiredAt=now)
            numbers = "、".join(str(u["no"]) for u in waiting)
            msg = f"{numbers} 号车到期未取，已自动过期"
            record(b, "系统", msg, now)
            notify(db, b["user"], b, msg, now)
            notify(db, "admin", b, b["name"] + " · " + msg, now)
            continue
        for minutes, flag, target in [
            (30, "userReminder", b["user"]),
            (60, "adminReminder", "admin"),
        ]:
            due = [
                u
                for u in waiting
                if u["state"] == "assigned"
                and not u.get(flag)
                and now >= pickup_time(b, u) + minutes * 60
            ]
            if not due:
                continue
            for u in due:
                u[flag] = now
            numbers = "、".join(str(u["no"]) for u in due)
            text = f"{numbers} 号车已超过取车时间 {minutes} 分钟"
            text = (
                b["name"] + " · " + text + "，请核实取车情况"
                if target == "admin"
                else text + "，请及时取车或取消该车预约"
            )
            notify(db, target, b, text, now)


def stage(b, now):
    if b["state"] != "allocated":
        return b["state"]
    states = {u["state"] for u in b["units"]}
    if states <= {"returned", "expired", "cancelled"}:
        if "returned" in states:
            return "closed"
        return "expired" if "expired" in states else "cancelled"
    if "out" in states and b["end"] <= now:
        return "overdue"
    if "checking" in states:
        return "checking"
    if "out" in states:
        return "out"
    if "redispatch" in states:
        return "redispatch"
    if any(
        u["state"] == "assigned" and now >= pickup_time(b, u) + 3600 for u in b["units"]
    ):
        return "latePickup"
    return "assigned"


def busy(reason, b, u, now):
    return dict(
        reason=reason,
        code=b["code"],
        department=b["dept"],
        booking=b["id"],
        start=u.get("taken", u.get("start", b["start"])),
        end=b["end"],
        unit=u["no"],
        late=b["end"] <= now and u["state"] == "out",
    )


def conflicts(db, start, end, now, skip=None, physical=False):
    """未来按计划估算。未验收和逾期占用不假定释放，交车时另查实物。"""
    result = {}
    for b in db["bookings"]:
        if b["state"] != "allocated" or b["id"] == skip:
            continue
        for unit in b["units"]:
            status = unit["state"]
            if status not in OCCUPYING or (status == "assigned" and b["end"] <= now):
                continue
            held = status == "checking" or (status == "out" and b["end"] <= now)
            overlap = (
                unit.get("taken", unit.get("start", b["start"])) < end
                and start < b["end"]
            )
            if held or overlap or (physical and status == "out"):
                reason = {"assigned": "已安排", "checking": "待验收", "out": "使用中"}[
                    status
                ]
                if status == "out" and b["end"] <= now:
                    reason = "逾期未还"
                if unit["car"] not in result or status != "assigned":
                    result[unit["car"]] = busy(reason, b, unit, now)
    return result


def available(db, start, end, now):
    blocked = conflicts(db, start, end, now)
    return [
        c["id"]
        for c in db["cars"]
        if not c.get("removed") and c["condition"] == "正常" and c["id"] not in blocked
    ]


def edit_car(db, payload, now, actor):
    op = payload.get("op")
    if op == "create":
        c = dict(id=uid(), history=[], version=0)
        db["cars"].append(c)
    else:
        c = find(db["cars"], payload.get("id"))
        check(
            not c.get("removed") and c["version"] == payload.get("version"),
            "车辆已变更，请刷新",
            409,
        )
    assigned = any(
        u["state"] in OCCUPYING and u.get("car") == c["id"]
        for b in db["bookings"]
        if b["state"] == "allocated"
        for u in b["units"]
    )
    if op == "remove":
        check(not assigned, "车辆还有交接或用车安排，不能删除")
        c["removed"] = True
        return
    plate = string(payload, "plate", "车牌", 14).upper()
    check(
        not any(
            x.get("plate") == plate and x != c and not x.get("removed")
            for x in db["cars"]
        ),
        "车牌已存在",
    )
    cond = payload.get("condition")
    check(
        cond in CONDITIONS and payload.get("kind") in CAR_TYPES,
        "请选择车辆类型及档案状态",
    )
    if assigned:
        check(c["plate"] == plate, "已安排的车辆暂时不能更换车牌")
        check(
            cond == c["condition"] or cond == "正常", "请先处理该车尚未结束的用车安排"
        )
    note = string(payload, "note", "维护说明", 400, False)
    c.update(
        plate=plate,
        model=string(payload, "model", "型号", 40),
        kind=payload["kind"],
        owner=string(payload, "owner", "车辆归属", 32, False),
        place=string(payload, "place", "停放地点", 90, False),
        condition=cond,
    )
    c["history"].insert(
        0, dict(at=now, actor=actor, text=cond + (" · " + note if note else ""))
    )
    c["version"] += 1


def submit(db, data, who, person, now, booking=None):
    start, end = timestamp(data, "start"), timestamp(data, "end")
    check(
        start >= now - 60 and end > max(now, start),
        "请确认出发时间未过，且返回时间晚于出发",
    )
    check(data.get("consent") is True, "请阅读并确认车辆保管责任")
    if booking is None:
        booking = dict(
            state="pending",
            id=uid(),
            code="YC" + str(1001 + len(db["bookings"])),
            user=who,
            dept=person["dept"],
            name=person["name"],
            units=[],
            log=[],
            version=0,
        )
        db["bookings"].insert(0, booking)
    else:
        check(booking["state"] == "revision", "只有打回的预约才能修改并重提")
    count = number(data, "count", "车辆数量")
    if not available(db, start, end, now):
        check(
            data.get("wait") is True, "当前暂无可用车辆，仍可提交并等待管理员回应", 409
        )
    booking.update(
        start=start,
        end=end,
        submitted=now,
        state="pending",
        count=count,
        people=number(data, "people", "人数"),
        km=number(data, "km", "预计公里数", 1000000),
        origin=string(data, "origin", "出发地点"),
        dest=string(data, "dest", "目的地"),
        purpose=string(data, "purpose", "用车事由", 300),
        need=string(data, "need", "用车条件", 200, False),
        consent=now,
        reason="",
    )
    record(booking, person["name"], f"提交预约 · {count} 辆，已确认保管责任", now)
    notify(db, "admin", booking, person["dept"] + " 提交用车需求", now)
    return booking


def allocate(db, b, data, now):
    ids = data.get("cars")
    check(
        isinstance(ids, list)
        and all(isinstance(x, str) for x in ids)
        and len(ids) == len(set(ids)) == b["count"],
        "必须按申请数量足额派车，否则请打回修改",
    )
    pickup = timestamp(data, "pickup")
    check(pickup < b["end"] and now < b["end"], "取车时间须早于计划还车时间")
    begin = min(b["start"], pickup)
    free = available(db, begin, b["end"], now)
    check(all(i in free for i in ids), "所选车辆已被占用或不可用，请重新选择", 409)
    b["plan"] = b["start"]
    b.update(
        start=begin,
        pickup=pickup,
        state="allocated",
        point=string(data, "point", "取车地点"),
        handoff=string(data, "handoff", "交接说明", 200, False),
    )
    b["units"] = [
        dict(car=i, no=n, state="assigned", plate=find(db["cars"], i)["plate"])
        for n, i in enumerate(ids, 1)
    ]


def change_assignment(db, b, data, actor, now):
    op = data["op"]
    check(b["state"] == "allocated" and now < b["end"], "预约已过期或尚未派车", 409)
    u = next((u for u in b["units"] if u["no"] == data.get("no")), None)
    check(u, "请选择车辆序号")
    no = u["no"]
    if op == "cancel_unit":
        check(u["state"] in UNPICKED, "仅可取消未交付的车辆", 409)
        u.update(state="cancelled", cancelledAt=now)
        msg = f"已取消 {no} 号车预约"
        plate = " · " + u["plate"] if u.get("plate") else ""
        notify(db, "admin", b, actor + " " + msg + plate, now)
    elif op == "unassign":
        check(u["state"] == "assigned", "仅可取消待取车辆的派车", 409)
        reason = string(data, "reason", "取消原因", 300)
        condition = data.get("condition", "保持原状态")
        check(condition in ("保持原状态", "维修中", "待检查"), "请选择原车处理方式")
        car = find(db["cars"], u["car"])
        if condition != "保持原状态":
            car.update(condition=condition, version=car["version"] + 1)
        car["history"].insert(
            0,
            dict(
                at=now,
                actor=actor,
                text=f"{b['code']} · {no} 号车取消派车 · {condition} · {reason}",
            ),
        )
        u.setdefault("changes", []).append(
            dict(
                at=now,
                actor=actor,
                plate=u["plate"],
                car=u["car"],
                reason=reason,
                condition=condition,
            )
        )
        for k in ("car", "plate", "userReminder", "adminReminder", "start", "pickup"):
            u.pop(k, None)
        u["state"] = "redispatch"
        msg = f"{no} 号车已取消派车，等待重新安排"
        notify(db, b["user"], b, msg, now)
    else:
        check(u["state"] == "redispatch", "仅可重新安排待补派车辆", 409)
        pickup = timestamp(data, "pickup")
        check(now - 60 <= pickup < b["end"], "新取车时间须在当前时间至还车时间之间")
        start = max(now, min(b["start"], pickup))
        cid = data.get("car")
        check(
            cid in available(db, start, b["end"], now),
            "所选车辆已被占用或不可用，请刷新",
            409,
        )
        car = find(db["cars"], cid)
        u.update(
            state="assigned", car=cid, plate=car["plate"], start=start, pickup=pickup
        )
        msg = f"{no} 号车已重新派车，请查看新的取车时间"
        notify(db, b["user"], b, msg, now)
    record(b, actor, msg, now)
    return b


def perform(db, who, person, data, now, pictures=None):

    admin, actor = person["role"] == "admin", person["name"]
    op = data.get("op")
    if op == "submit":
        check(not admin, "仅用车人可提交预约", 403)
        return submit(db, data, who, person, now)
    b = find(db["bookings"], data.get("id"))
    check(admin or b["user"] == who, "不能操作他人预约", 403)
    check(b["version"] == data.get("version"), "预约已更新，请刷新后重试", 409)
    check(
        admin
        == (
            op
            in (
                "dispatch",
                "reject",
                "give",
                "inspect",
                "approve",
                "deny",
                "withdraw",
                "unassign",
                "reassign",
            )
        ),
        "当前角色没有该操作权限",
        403,
    )
    audience = b["user"] if admin else "admin"
    if op in ("cancel_unit", "unassign", "reassign"):
        return change_assignment(db, b, data, actor, now)
    if op == "resubmit":
        return submit(db, data, who, person, now, b)
    if op in ("dispatch", "reject", "withdraw"):
        if op == "withdraw":
            check(
                b["state"] == "allocated"
                and all(u["state"] == "assigned" for u in b["units"]),
                "已有交车记录，不能撤回安排",
            )
        else:
            check(b["state"] == "pending", "该预约已处理", 409)
        if op == "dispatch":
            allocate(db, b, data, now)
            msg = f"已安排 {b['count']} 辆车，请查看取车信息"
        else:
            b.update(
                state="revision",
                reason=string(data, "reason", "打回原因", 300),
                units=[],
            )
            if "plan" in b:
                b["start"] = b.pop("plan")
            for key in ["point", "pickup", "handoff"]:
                b.pop(key, None)
            msg = "打回修改 · " + b["reason"]
    elif op == "cancel":
        check(
            b["state"] in ("revision", "pending", "allocated")
            and all(u["state"] in (*UNPICKED, "cancelled") for u in b["units"])
            and (
                b["state"] != "allocated"
                or any(u["state"] in UNPICKED for u in b["units"])
            ),
            "交车后不能取消，请办理还车",
        )
        b.update(state="cancelled")
        for unit in b["units"]:
            if unit["state"] in UNPICKED:
                unit.update(state="cancelled", cancelledAt=now)
        msg = "已取消预约"
    elif op in ("extend", "approve", "deny"):
        pending = b.get("extension", {}).get("state") == "pending"
        check(
            b["state"] == "allocated" and any(u["state"] == "out" for u in b["units"]),
            "仅用车中可办理延期",
        )
        if op == "extend":
            check(not pending, "已有待处理的延期申请")
            until = timestamp(data, "until")
            check(until > max(b["end"], now), "延期时间必须晚于原计划和当前时间")
            b["extension"] = dict(
                state="pending",
                until=until,
                reason=string(data, "reason", "延期原因", 300),
            )
            msg = "提交延期申请"
        else:
            check(pending, "没有待处理的延期申请")
            ext = b["extension"]
            if op == "approve":
                check(ext["until"] > now, "申请的新还车时间已过")
                blocked = conflicts(db, b["end"], ext["until"], now, b["id"])
                check(
                    not any(
                        u["car"] in blocked
                        for u in b["units"]
                        if u["state"] in ("out", "assigned")
                    ),
                    "延期与其他安排冲突，不能通过",
                    409,
                )
                b["end"] = ext["until"]
                ext.update(state="approved")
                msg = "延期已通过"
            else:
                ext.update(
                    state="denied", reply=string(data, "reason", "不同意的原因", 300)
                )
                msg = "延期未通过 · " + ext["reply"]
    elif op in ("give", "return", "inspect"):
        check(b["state"] == "allocated", "尚未派车")
        unit = next((u for u in b["units"] if u["no"] == data.get("no")), None)
        check(unit, "请选择本次用车序号")
        check(unit["state"] in OCCUPYING, "该车辆不在交接流程中", 409)
        car = find(db["cars"], unit["car"])
        if op == "give":
            check(
                unit["state"] == "assigned" and now < b["end"], "车辆已交出或预约已过期"
            )
            blocked = conflicts(db, now, b["end"], now, b["id"], True)
            check(
                car["condition"] == "正常" and car["id"] not in blocked,
                "车辆尚未收回或当前不可交付",
                409,
            )
            unit.update(state="out", taken=now, givenBy=actor)
            msg = "管理员已确认交车"
        elif op == "return":
            check(unit["state"] == "out", "这辆车暂时不能提交还车")
            answers = data.get("answers")
            check(
                isinstance(answers, list)
                and len(answers) == len(ITEMS)
                and all(x in ("无", "有") for x in answers),
                "请逐项确认车况",
            )
            check(pictures and 1 <= len(pictures) <= 3, "请上传 1 至 3 张还车照片")
            unit.update(
                state="checking",
                submitted=now,
                photos=pictures,
                answers=answers,
                parking=string(data, "parking", "停车位置", 100),
                details=string(
                    data, "details", "异常经过及处理情况", 600, "有" in answers
                ),
            )
            if b.get("extension", {}).get("state") == "pending" and not any(
                x["state"] == "out" for x in b["units"]
            ):
                b["extension"]["state"] = "ended"
            msg = "已提交还车，等待验收"
        else:
            check(unit["state"] == "checking", "请等待用车人提交还车")
            result = data.get("condition")
            check(result in CONDITIONS[:3], "请选择验收结果")
            note = string(data, "note", "验收说明", 400, result != "正常")
            unit.update(
                state="returned",
                returned=now,
                checkedBy=actor,
                result=result,
                note=note,
            )
            car.update(
                place=unit["parking"], condition=result, version=car["version"] + 1
            )
            car["history"].insert(
                0,
                dict(
                    at=now,
                    actor=actor,
                    text=b["code"] + " 收车 · " + result + " " + note,
                ),
            )
            msg = "验收完成 · " + result
        msg = f"{unit['no']} 号车 · {msg}"
    else:
        raise Problem("不支持的操作")
    record(b, actor, msg, now)
    notify(db, audience, b, msg, now)
    return b
