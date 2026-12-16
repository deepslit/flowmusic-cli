import hashlib
import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .auth import Row
from .errors import invalid
from .winsec import private_file

DDL = """
CREATE TABLE IF NOT EXISTS operations(
 id TEXT PRIMARY KEY, kind TEXT NOT NULL, status TEXT NOT NULL,
 created TEXT DEFAULT CURRENT_TIMESTAMP,
 info TEXT NOT NULL, model TEXT, tokens_before REAL, tokens_after REAL);
CREATE TABLE IF NOT EXISTS requests(
 key TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, operation TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS clips(
 op TEXT, asset_id TEXT, PRIMARY KEY(op,asset_id));
CREATE TABLE IF NOT EXISTS local_files(
 op TEXT, asset_id TEXT, path TEXT, PRIMARY KEY(op,asset_id,path));
CREATE TABLE IF NOT EXISTS checksums(
 op TEXT, path TEXT, digest TEXT, PRIMARY KEY(op,path));
CREATE TABLE IF NOT EXISTS library(
 id TEXT PRIMARY KEY, title TEXT NOT NULL, tags TEXT NOT NULL, rating INTEGER NOT NULL,
 parent TEXT, family TEXT NOT NULL, path TEXT NOT NULL, duration REAL NOT NULL,
 created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS library_family ON library(family);
"""


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class Store:
    def __init__(self, directory: Path, *, readonly: bool = False):
        self.path = directory / "catalog.sqlite"
        self.readonly = readonly
        if readonly:
            return
        if not self.path.exists():
            try:
                private_file(self.path).close()
            except FileExistsError:
                pass
        with self.open() as conn:
            conn.executescript(DDL)

    @contextmanager
    def open(self) -> Generator[sqlite3.Connection, None, None]:
        db = (
            sqlite3.connect(self.path.absolute().as_uri() + "?mode=ro", uri=True, timeout=15)
            if self.readonly
            else sqlite3.connect(self.path, timeout=15)
        )
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def previous(self, request: tuple[str, str]) -> Row | None:
        with self.open() as db:
            if (
                self.readonly
                and not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='requests'"
                ).fetchone()
            ):
                return None
            row = db.execute(
                "SELECT fingerprint, operation FROM requests WHERE key=?", (request[0],)
            ).fetchone()
        if not row:
            return None
        if row[0] != request[1]:
            raise invalid("Request ID already used with different parameters.")
        return self.find(row[1])

    def unsettled(self) -> str | None:
        with self.open() as db:
            row = db.execute("""SELECT id FROM operations WHERE tokens_before IS NOT NULL
                AND status!='FAILED' AND tokens_after IS NULL
                AND json_extract(info,'$.confirmed_tokens') IS NULL
                ORDER BY rowid DESC LIMIT 1
                """).fetchone()
        return str(row[0]) if row else None

    def latest_billed(self, key: str) -> bool:
        with self.open() as db:
            row = db.execute("""SELECT id FROM operations WHERE tokens_before IS NOT NULL
                AND status!='FAILED' ORDER BY rowid DESC LIMIT 1""").fetchone()
        return bool(row and row[0] == key)

    def start(self, kind: str, before: float | None, request: tuple[str, str] | None = None) -> str:
        key = uuid4().hex
        with self.open() as db:
            db.execute(
                "INSERT INTO operations(id,kind,status,info,tokens_before) "
                "VALUES(?,?,'STARTED','{}',?)",
                (key, kind, before),
            )
            if request:
                db.execute("INSERT INTO requests VALUES(?,?,?)", (*request, key))
        return key

    def record(self, key: str, status: str, info: Row, after: float | None = None) -> None:
        with self.open() as db:
            if status == "FAILED":
                db.execute("DELETE FROM requests WHERE operation=?", (key,))
            db.execute(
                "UPDATE operations SET status=?,info=?,tokens_after=coalesce(?,tokens_after),"
                " model=coalesce(?,model) WHERE id=?",
                (status, json.dumps(info), after, info.get("model"), key),
            )

    def asset(self, key: str, clip: str, path: Path | None = None) -> None:
        with self.open() as db:
            db.execute("INSERT OR IGNORE INTO clips VALUES(?,?)", (key, clip))
            if path:
                db.execute(
                    "INSERT OR IGNORE INTO local_files VALUES(?,?,?)", (key, clip, str(path))
                )

                if path.is_file():
                    db.execute(
                        "INSERT OR IGNORE INTO checksums VALUES(?,?,?)",
                        (key, str(path), digest(path)),
                    )

    def verify(self, key: str, path: Path) -> None:
        with self.open() as db:
            if (
                self.readonly
                and not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='checksums'"
                ).fetchone()
            ):
                return
            row = db.execute(
                "SELECT digest FROM checksums WHERE op=? AND path=?", (key, str(path))
            ).fetchone()
        if row and digest(path) != row[0]:
            raise invalid("File content changed since delivery. Use a new destination.")

    def rows(self, limit: int = 25, key: str | None = None) -> list[Row]:
        with self.open() as db:
            rows = db.execute(
                """
                SELECT o.*, (SELECT json_group_array(asset_id) FROM clips WHERE op=o.id) assets,
                (SELECT json_group_array(path) FROM local_files WHERE op=o.id) files
                FROM operations o WHERE ? IS NULL OR o.id=? ORDER BY o.rowid DESC LIMIT ?
            """,
                (key, key, limit),
            ).fetchall()
        return [dict(r) | {k: json.loads(r[k]) for k in ("info", "assets", "files")} for r in rows]

    def find(self, key: str) -> Row:
        rows = self.rows(key=key)
        if not rows:
            raise invalid("Unknown local operation.")
        return rows[0]

    def usage(self) -> Row:
        with self.open() as db:
            sums = db.execute("""SELECT count(*) operations,
             sum(CASE WHEN tokens_after IS NULL AND status!='FAILED'
             AND json_extract(info,'$.confirmed_tokens') IS NULL THEN 1 ELSE 0 END) pending,
             coalesce(sum(json_extract(info,'$.confirmed_tokens')),0) confirmed_tokens,
             coalesce(sum(max(0,tokens_before-tokens_after)),0) observed_tokens
             FROM operations WHERE tokens_before IS NOT NULL""").fetchone()
            count = db.execute("""SELECT count(DISTINCT asset_id) FROM clips JOIN operations
             ON op=id WHERE status IN ('DONE','PARTIAL') AND kind IN ('generate','edit','stems')
             """).fetchone()[0]
        return dict(sums) | {"unique_assets": count, "pending": sums["pending"] or 0}
