"""Disk-backed search for the desktop UI; no source JSON is read by query().

Call ensure_indexes/refresh in a worker thread: the initial import intentionally
uses stdlib json.load. Store instances hold no connections or dataset in memory,
so the same instance can safely be used by Tk and its background workers.
"""
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import sqlite3
import zlib

_SCHEMA_VERSION = "1"
_SCOPES = ("title", "output_names", "outputs", "materials", "tools", "stations", "metadata")


def _normal(value):
    return str(value if value is not None else "").strip().casefold()


def _clean(values):
    return [text for value in values if (text := _normal(value))]


def _names(value):
    return _clean(value.get(k) for k in ("nameZh", "nameEn", "id"))


def _searchable(value):
    result = _names(value)
    for alternative in value.get("alternatives") or []:
        result += _clean(alternative.get(k) for k in (
            "nameZh", "nameEn", "id", "resolvedId", "nameSource", "nameSourceZh", "status"))
    return result


def _items(value):
    result = _searchable(value) + _clean(value.get("candidates") or []) + _clean(value.get("tags") or [])
    for tag in value.get("tagDetails") or []:
        result += _searchable(tag)
        for member in tag.get("members") or []:
            result += _searchable(member)
    return result


def _fields(row, kind):
    if kind == "crops":
        # The farming UI searches the three name fields as a joined string.
        return {"title": [_normal(" ".join(str(row.get(k) or "") for k in ("id", "nameZh", "nameEn")))]}
    inputs, outputs = row.get("inputs") or [], row.get("outputs") or []
    return {
        "title": _searchable(row),
        "output_names": [v for item in outputs for v in _searchable(item)],
        "outputs": [v for item in outputs for v in _items(item)],
        "materials": [v for item in inputs if not item.get("isTool") for v in _items(item)],
        "tools": [v for item in inputs if item.get("isTool") for v in _items(item)],
        "stations": [v for item in (row.get("workstations") or []) + (row.get("craftLocations") or []) for v in _names(item)],
        "metadata": _clean([row.get("source"), row.get("category")]),
    }


def _score(encoded, query):
    """Evaluate a precomputed field list, never the full recipe/detail JSON."""
    # json encoding avoids boundary matches and supports arbitrary Unicode/NUL.
    values = json.loads(encoded)
    if query in values:
        return 2
    return int(any(query in value for value in values))


def _kind(kind):
    aliases = {"recipe": "recipes", "recipes": "recipes", "crop": "crops", "crops": "crops"}
    try:
        return aliases[kind]
    except (KeyError, TypeError):
        raise ValueError("kind must be recipes or crops") from None


class Store:
    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connection() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS imports (
                    kind TEXT PRIMARY KEY, path TEXT NOT NULL, size INTEGER NOT NULL,
                    mtime_ns INTEGER NOT NULL, sha256 TEXT NOT NULL,
                    schema_version TEXT NOT NULL, count INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS entries (
                    kind TEXT NOT NULL, ordinal INTEGER NOT NULL, key TEXT NOT NULL,
                    id TEXT NOT NULL, nameZh TEXT NOT NULL, nameEn TEXT NOT NULL,
                    source TEXT NOT NULL, branch TEXT NOT NULL,
                    title TEXT NOT NULL, output_names TEXT NOT NULL, outputs TEXT NOT NULL,
                    materials TEXT NOT NULL, tools TEXT NOT NULL, stations TEXT NOT NULL,
                    metadata TEXT NOT NULL, PRIMARY KEY(kind, ordinal), UNIQUE(kind, key)
                );
                CREATE TABLE IF NOT EXISTS details (
                    kind TEXT NOT NULL, key TEXT NOT NULL, payload BLOB NOT NULL,
                    PRIMARY KEY(kind, key)
                );
                CREATE INDEX IF NOT EXISTS entries_source ON entries(kind, source, ordinal);
                CREATE INDEX IF NOT EXISTS entries_branch ON entries(kind, branch, ordinal);
            """)

    @contextmanager
    def _connection(self):
        db = sqlite3.connect(str(self.db_path), timeout=60)
        db.row_factory = sqlite3.Row
        db.create_function("field_score", 2, _score, deterministic=True)
        try:
            yield db
        finally:
            db.close()

    def ensure_indexes(self, data_dir):
        """Import each existing dataset only when its path/stat signature changes.

        SHA-256 and input stat are recorded on successful imports. Missing files
        preserve an existing index (a scanner may still be creating its output).
        """
        changed = {}
        for kind in ("recipes", "crops"):
            path = Path(data_dir) / (kind + ".json")
            changed[kind] = False
            if not path.is_file():
                continue
            stat = path.stat()
            signature = (str(path.resolve()), stat.st_size, stat.st_mtime_ns, _SCHEMA_VERSION)
            with self._connection() as db:
                old = db.execute("SELECT path,size,mtime_ns,schema_version FROM imports WHERE kind=?", (kind,)).fetchone()
            if old is None or tuple(old) != signature:
                self.refresh(kind, path)
                changed[kind] = True
        return changed

    def refresh(self, kind, json_path):
        """Replace only this kind, atomically; malformed input leaves it intact."""
        kind = _kind(kind)
        path = Path(json_path).resolve()
        # Hash and parse the same open file. An atomic scanner rename cannot mix
        # the data with the signature of the replacement file.
        with path.open("rb") as stream:
            import os
            stat = os.fstat(stream.fileno())
            digest = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
            stream.seek(0)
            document = json.load(stream)
        rows = document.get(kind) if isinstance(document, dict) else None
        if not isinstance(rows, list):
            raise ValueError(f"Expected an object containing a {kind} array")
        with self._connection() as db:
            try:
                db.execute("BEGIN IMMEDIATE")
                db.execute("DELETE FROM entries WHERE kind=?", (kind,))
                db.execute("DELETE FROM details WHERE kind=?", (kind,))
                for ordinal, row in enumerate(rows):
                    if not isinstance(row, dict):
                        raise ValueError(f"{kind}[{ordinal}] must be an object")
                    key = f"{kind}:{ordinal}"
                    fields = _fields(row, kind)
                    context = row.get("sourceContext") or {}
                    values = (kind, ordinal, key, *(str(row.get(k) or "") for k in ("id", "nameZh", "nameEn", "source")),
                              str(context.get("branch") or ""),
                              *(json.dumps(fields.get(scope, []), ensure_ascii=False, separators=(",", ":")) for scope in _SCOPES))
                    db.execute("INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", values)
                    payload = json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                    db.execute("INSERT INTO details VALUES (?,?,?)", (kind, key, zlib.compress(payload, 1)))
                db.execute("INSERT OR REPLACE INTO imports VALUES (?,?,?,?,?,?,?)", (
                    kind, str(path), stat.st_size, stat.st_mtime_ns, digest.hexdigest(), _SCHEMA_VERSION, len(rows)))
                db.commit()
            except BaseException:
                db.rollback()
                raise
        return len(rows)

    def query(self, kind, q="", mode="make", source="", branch="", page=1, page_size=20):
        kind, q = _kind(kind), _normal(q)
        page_size = int(page_size)
        if page_size < 1:
            raise ValueError("page_size must be positive")
        page = max(1, int(page))
        clauses, parameters = ["kind=:kind"], {"kind": kind, "q": q}
        if source:
            clauses.append("source=:source")
            parameters["source"] = source
        if branch:
            clauses.append("(branch='base' OR branch=:branch)")
            parameters["branch"] = branch
        where = " AND ".join(clauses)
        target = """CASE WHEN field_score(output_names,:q)=2 THEN 600
            WHEN field_score(title,:q)=2 THEN 500
            WHEN field_score(title,:q)>0 THEN 400
            WHEN field_score(output_names,:q)>0 THEN 300
            WHEN field_score(outputs,:q)>0 THEN 250 ELSE 0 END"""
        if not q:
            score = "1"
        elif kind == "crops":
            score = "CASE WHEN field_score(title,:q)>0 THEN 1 ELSE 0 END"
        elif mode == "make":
            score = target
        elif mode in ("materials", "tools", "stations"):
            score = f"field_score({mode},:q)"
        elif mode == "all":
            score = f"""CASE WHEN ({target})>0 THEN ({target})
                WHEN field_score(materials,:q)>0 OR field_score(tools,:q)>0
                OR field_score(stations,:q)>0 OR field_score(metadata,:q)>0 THEN 100 ELSE 0 END"""
        else:
            score = "0"
        # MATERIALIZED evaluates the score once per candidate, and summaries
        # never touch the large compressed detail table. A read transaction
        # keeps count and page consistent while another thread refreshes.
        cte = f"WITH matches AS MATERIALIZED (SELECT key,id,nameZh,nameEn,source,ordinal,({score}) AS score FROM entries WHERE {where}) "
        with self._connection() as db:
            db.execute("BEGIN")
            total = db.execute(cte + "SELECT count(*) FROM matches WHERE score>0", parameters).fetchone()[0]
            pages = max(1, (total + page_size - 1) // page_size)
            page = min(page, pages)
            parameters.update(limit=page_size, offset=(page - 1) * page_size)
            rows = db.execute(cte + "SELECT key,id,nameZh,nameEn,source FROM matches WHERE score>0 ORDER BY score DESC,ordinal LIMIT :limit OFFSET :offset", parameters).fetchall()
        return {"rows": [dict(row) for row in rows], "total": total, "page": page, "pages": pages}

    def detail(self, kind, key):
        kind = _kind(kind)
        with self._connection() as db:
            row = db.execute("SELECT payload FROM details WHERE kind=? AND key=?", (kind, str(key))).fetchone()
        return json.loads(zlib.decompress(row[0])) if row else None

    def filters(self, kind):
        kind = _kind(kind)
        with self._connection() as db:
            db.execute("BEGIN")
            sources = [row[0] for row in db.execute("SELECT source FROM entries WHERE kind=? GROUP BY source ORDER BY min(ordinal)", (kind,)) if row[0]]
            branches = [row[0] for row in db.execute("SELECT DISTINCT branch FROM entries WHERE kind=? AND branch NOT IN ('','base','common') ORDER BY branch", (kind,))]
        return {"sources": sources, "branches": branches}
