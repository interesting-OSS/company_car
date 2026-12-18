"""在公司服务器 Web 容器内只读检查数据库和照片的一致性。"""

from hashlib import sha256
from sqlalchemy import select
from store import photos
from app import create_app

app = create_app()
store = app.extensions["fleet_store"]
with store.transaction() as conn:
    with store.fleet(conn) as data:
        references = {
            k for b in data["bookings"] for u in b["units"] for k in u.get("photos", [])
        }
        index = dict(conn.execute(select(photos.c.id, photos.c.sha256)).all())
        problems = references.symmetric_difference(index)
        for key, value in index.items():
            path = store.folder / (key + ".jpg")
            if not path.is_file() or sha256(path.read_bytes()).hexdigest() != value:
                problems.add(key)
        print(
            f"预约 {len(data['bookings'])}，照片索引 {len(index)}，异常 {len(problems)}"
        )
        if problems:
            raise SystemExit("请核查照片或索引 " + ", ".join(sorted(problems)[:10]))
