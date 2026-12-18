"""仅通过服务器终端初始化第一个管理员。"""

import os
from getpass import getpass
from sqlalchemy import select
import auth
from store import Store
from fleet import Problem


def bootstrap():
    store = Store(os.environ["FLEET_DATA"])
    staff = input("首位管理员工号 > ").strip()
    name = input("管理员姓名 > ").strip()
    dept = input("部门 > ").strip()
    p = getpass("密码（12 位以上）> ")
    if not p or getpass("确认密码 > ") != p:
        raise SystemExit("两次输入不一致")
    try:
        with store.transaction(True) as c:
            if c.scalar(select(auth.users.c.id)):
                raise SystemExit("已初始化，请在网页账号管理中添加用户")
            auth.add(
                c,
                dict(staff=staff, name=name, dept=dept, role="admin", password=p),
                False,
            )
    except Problem as e:
        raise SystemExit(str(e))
    print("已创建管理员，请通过 HTTPS 入口登录")


if __name__ == "__main__":
    bootstrap()
