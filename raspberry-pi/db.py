"""
db.py — SQLite (Coklu durum + Doluluk + Lamba destekli)
"""
import sqlite3
import time
import json
from contextlib import contextmanager

DB_PATH = "/home/samet/cop_kutusu/data.db"

STATUS_NAMES = {
    0: "Normal",
    1: "Kutu dolu",
    2: "Yabanci cisim",
    3: "Sensor hatasi",
    4: "Kutu yerinde degil",
    5: "Kapak 2 gundur acilmadi",
    6: "Calinma suphesi",
    7: "RTC hatasi",
}

STATUS_PRIORITY = {
    6: 0, 1: 1, 4: 2, 7: 3, 3: 4, 2: 5, 5: 6, 0: 99,
}


def init_db():
    with get_conn() as conn:
        cur = conn.cursor()

        cur.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                box_id      TEXT NOT NULL,
                mesh_from   INTEGER,
                status      INTEGER NOT NULL,
                box_ts      INTEGER,
                received_at INTEGER NOT NULL,
                raw         TEXT
            )
        """)

        cur.execute("""
            CREATE TABLE IF NOT EXISTS box_state (
                box_id        TEXT PRIMARY KEY,
                status        INTEGER NOT NULL,
                statuses      TEXT,
                fillpct       INTEGER,
                lamp          INTEGER,
                night         INTEGER,
                last_box_ts   INTEGER,
                last_seen_at  INTEGER NOT NULL,
                mesh_from     INTEGER
            )
        """)

        cur.execute("PRAGMA table_info(box_state)")
        cols = [row[1] for row in cur.fetchall()]
        if "statuses" not in cols:
            cur.execute("ALTER TABLE box_state ADD COLUMN statuses TEXT")
        if "fillpct" not in cols:
            cur.execute("ALTER TABLE box_state ADD COLUMN fillpct INTEGER")
        if "lamp" not in cols:
            cur.execute("ALTER TABLE box_state ADD COLUMN lamp INTEGER")
        if "night" not in cols:
            cur.execute("ALTER TABLE box_state ADD COLUMN night INTEGER")

        cur.execute("CREATE INDEX IF NOT EXISTS idx_msg_box ON messages(box_id, received_at)")
        cur.execute("CREATE INDEX IF NOT EXISTS idx_msg_status ON messages(status, received_at)")

        conn.commit()


@contextmanager
def get_conn():
    conn = sqlite3.connect(DB_PATH, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def get_primary_status(statuses):
    if not statuses:
        return 0
    return min(statuses, key=lambda s: STATUS_PRIORITY.get(s, 99))


def insert_message_multi(box_id, statuses, box_ts, mesh_from, raw,
                         fillpct=None, lamp=None, night=None):
    if not statuses:
        statuses = [0]

    now = int(time.time())
    primary = get_primary_status(statuses)
    statuses_json = json.dumps(statuses)

    with get_conn() as conn:
        cur = conn.cursor()

        for s in statuses:
            cur.execute("""
                INSERT INTO messages (box_id, mesh_from, status, box_ts, received_at, raw)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (box_id, mesh_from, s, box_ts, now, raw))

        cur.execute("""
            INSERT INTO box_state (box_id, status, statuses, fillpct, lamp, night,
                                   last_box_ts, last_seen_at, mesh_from)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(box_id) DO UPDATE SET
                status       = excluded.status,
                statuses     = excluded.statuses,
                fillpct      = excluded.fillpct,
                lamp         = excluded.lamp,
                night        = excluded.night,
                last_box_ts  = excluded.last_box_ts,
                last_seen_at = excluded.last_seen_at,
                mesh_from    = excluded.mesh_from
        """, (box_id, primary, statuses_json, fillpct, lamp, night,
              box_ts, now, mesh_from))

        conn.commit()


def insert_message(box_id, status, box_ts, mesh_from, raw):
    insert_message_multi(box_id, [status], box_ts, mesh_from, raw)


def _parse_statuses(row_statuses, fallback_status):
    if row_statuses:
        try:
            return json.loads(row_statuses)
        except (json.JSONDecodeError, TypeError):
            pass
    return [fallback_status] if fallback_status is not None else [0]


def get_all_boxes():
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT box_id, status, statuses, fillpct, lamp, night,
                   last_box_ts, last_seen_at, mesh_from
            FROM box_state
            ORDER BY box_id
        """).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d["statuses"] = _parse_statuses(d.get("statuses"), d.get("status"))
            result.append(d)
        return result


def get_box_history(box_id, limit=50):
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT status, box_ts, received_at, raw
            FROM messages
            WHERE box_id = ?
            ORDER BY received_at DESC
            LIMIT ?
        """, (box_id, limit)).fetchall()
        return [dict(r) for r in rows]


def get_full_boxes():
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT box_id, status, statuses, last_seen_at
            FROM box_state
            ORDER BY last_seen_at ASC
        """).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            statuses = _parse_statuses(d.get("statuses"), d.get("status"))
            if 1 in statuses:
                d["statuses"] = statuses
                result.append(d)
        return result


def get_problem_boxes():
    with get_conn() as conn:
        rows = conn.execute("""
            SELECT box_id, status, statuses, last_seen_at
            FROM box_state
            ORDER BY last_seen_at ASC
        """).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            statuses = _parse_statuses(d.get("statuses"), d.get("status"))
            problems = [s for s in statuses if s > 1]
            if problems:
                d["statuses"] = statuses
                result.append(d)
        return result


if __name__ == "__main__":
    import os
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    init_db()
    print(f"DB hazir: {DB_PATH}")
