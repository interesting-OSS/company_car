"""业务写入以 revision 行为互斥锁，照片仅保存私有文件索引。"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
from sqlalchemy import (
    create_engine,
    MetaData,
    Column,
    Table,
    String,
    Integer,
    Text,
    select,
    update,
    insert,
    URL,
    BigInteger,
)
from sqlalchemy.dialects.mysql import LONGTEXT

schema = MetaData()
accounts = Table(
    "accounts",
    schema,
    Column("id", String(40), primary_key=True),
    Column("staff", String(32), unique=True, nullable=False),
    Column("password", String(255), nullable=False),
    Column("name", String(40), nullable=False),
    Column("dept", String(60), nullable=False),
    Column("role", String(10), nullable=False),
    Column("active", Integer, nullable=False),
    Column("rotate", Integer, nullable=False),
)
sessions = Table(
    "sessions",
    schema,
    Column("digest", String(64), primary_key=True),
    Column("user", String(40), index=True),
    Column("expires", BigInteger, index=True),
)
meta = Table(
    "fleet_revision",
    schema,
    Column("id", Integer, primary_key=True),
    Column("revision", BigInteger, nullable=False),
)
photos = Table(
    "private_photos",
    schema,
    Column("id", String(32), primary_key=True),
    Column("owner", String(40)),
    Column("sha256", String(64)),
)
tables = {
    key: Table(
        "web_" + key,
        schema,
        Column("seq", Integer, primary_key=True, autoincrement=True),
        Column("id", String(32), unique=True, nullable=False),
        Column("payload", Text().with_variant(LONGTEXT(), "mysql"), nullable=False),
    )
    for key in ("cars", "bookings", "notices")
}


def encode(row):
    return json.dumps(row, ensure_ascii=False, separators=(",", ":"), sort_keys=True)


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.folder = self.root / "photos"
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        url = URL.create(
            "mysql+pymysql",
            username=os.environ["DB_USER"],
            password=os.environ["DB_PASSWORD"],
            host=os.getenv("DB_HOST", "db"),
            port=int(os.getenv("DB_PORT", "3306")),
            database=os.environ["DB_NAME"],
            query={"charset": "utf8mb4"},
        )
        self.engine = create_engine(url, pool_pre_ping=True, pool_recycle=900)
        schema.create_all(self.engine)
        with self.engine.begin() as c:
            if c.scalar(select(meta.c.id)) is None:
                c.execute(insert(meta).values(id=1, revision=0))

    @contextmanager
    def transaction(self, write=False):
        with self.engine.begin() as c:
            if write:
                c.execute(
                    select(meta.c.revision).where(meta.c.id == 1).with_for_update()
                ).one()
            yield c

    @contextmanager
    def fleet(self, c, write=False):
        data, prev = {}, {}
        for key, t in tables.items():
            ordered = t.c.seq if key == "cars" else t.c.seq.desc()
            pairs = c.execute(select(t.c.id, t.c.payload).order_by(ordered)).all()
            data[key] = [json.loads(raw) for _, raw in pairs]
            if write:
                prev[key] = dict(pairs)
        yield data
        if write:
            dirty = False
            for key, t in tables.items():
                for row in data[key] if key == "cars" else reversed(data[key]):
                    raw = encode(row)
                    old = prev[key].get(row["id"])
                    if old == raw:
                        continue
                    dirty = True
                    if old is None:
                        c.execute(t.insert().values(id=row["id"], payload=raw))
                    else:
                        c.execute(
                            update(t).where(t.c.id == row["id"]).values(payload=raw)
                        )
            if dirty:
                c.execute(update(meta).values(revision=meta.c.revision + 1))
