import sqlite3
import time
from pathlib import Path

from .. import places, settings
from .normalize import without_container

def _default_db_path() -> Path:
    return settings.path("session.storage.path")

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id            TEXT PRIMARY KEY,
    ide           TEXT NOT NULL,
    project       TEXT,
    cwd           TEXT,
    model         TEXT,
    feature       TEXT,
    branch        TEXT,
    created_at    TEXT NOT NULL,
    closed_at     TEXT,
    graph_enabled INTEGER DEFAULT 0,
    name          TEXT,
    team          TEXT,
    agent_name    TEXT,
    lead_session  TEXT,
    forked_from   TEXT  -- JSON: the ids of the sessions it goes on from under a new id
);

CREATE TABLE IF NOT EXISTS messages (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id    TEXT NOT NULL REFERENCES sessions(id),
    seq           INTEGER NOT NULL,
    type          TEXT NOT NULL,
    content       TEXT,
    ts            TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_msg_unique ON messages(session_id, seq);
CREATE INDEX IF NOT EXISTS idx_msg_session_seq ON messages(session_id, seq);
CREATE INDEX IF NOT EXISTS idx_msg_ts ON messages(ts);

CREATE TABLE IF NOT EXISTS tool_calls (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL REFERENCES sessions(id),
    call_id         TEXT NOT NULL,
    tool            TEXT NOT NULL,
    tool_type       TEXT DEFAULT 'builtin',
    server_name     TEXT,
    parent_call_id  TEXT,  -- the call that started the sub-agent this call is from
    parent_skill    TEXT,
    args            TEXT,
    result          TEXT,
    duration_ms     INTEGER,
    seq_before      INTEGER,
    seq_after       INTEGER,
    ts              TEXT NOT NULL,
    is_error        INTEGER
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_tc_unique ON tool_calls(session_id, call_id);
CREATE INDEX IF NOT EXISTS idx_tc_session ON tool_calls(session_id);
CREATE INDEX IF NOT EXISTS idx_tc_call ON tool_calls(call_id);
CREATE INDEX IF NOT EXISTS idx_tc_parent ON tool_calls(parent_call_id);
CREATE INDEX IF NOT EXISTS idx_tc_tool ON tool_calls(tool);

CREATE TABLE IF NOT EXISTS file_ops (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES sessions(id),
    call_id     TEXT NOT NULL,
    op          TEXT NOT NULL,
    path        TEXT NOT NULL,
    file_type   TEXT,
    project     TEXT,
    skill_name  TEXT,
    seq         INTEGER NOT NULL,
    ts          TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_fo_unique ON file_ops(session_id, call_id, op, path);
CREATE INDEX IF NOT EXISTS idx_fo_session ON file_ops(session_id);
CREATE INDEX IF NOT EXISTS idx_fo_type ON file_ops(file_type);
CREATE INDEX IF NOT EXISTS idx_fo_project ON file_ops(project);

CREATE TABLE IF NOT EXISTS session_stats (
    session_id    TEXT PRIMARY KEY REFERENCES sessions(id),
    message_count INTEGER DEFAULT 0,
    tool_count    INTEGER DEFAULT 0,
    skill_count   INTEGER DEFAULT 0,
    read_count    INTEGER DEFAULT 0,
    write_count   INTEGER DEFAULT 0,
    bash_count    INTEGER DEFAULT 0,
    duration_min  INTEGER,
    updated_at    TEXT NOT NULL,
    -- Token/cost accounting. These were present in long-lived databases but
    -- missing from this schema, so a fresh install got 9 columns while the
    -- queries referenced 16 and any query touching these crashed with
    -- "no such column" (query_projects served the dashboard's Projects view).
    tokens_input       INTEGER DEFAULT 0,
    tokens_output      INTEGER DEFAULT 0,
    cost               INTEGER DEFAULT 0,
    turn_count         INTEGER DEFAULT 0,
    tokens_reasoning   INTEGER DEFAULT 0,
    tokens_cache_read  INTEGER DEFAULT 0,
    tokens_cache_write INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS skills (
    name           TEXT PRIMARY KEY,
    total_calls    INTEGER DEFAULT 0,
    last_invoked   TEXT,
    first_invoked  TEXT
);

CREATE TABLE IF NOT EXISTS knowledge (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT NOT NULL,
    type            TEXT NOT NULL,
    session_id      TEXT REFERENCES sessions(id),
    project         TEXT,
    skills          TEXT,
    summary         TEXT,
    evidence        TEXT,
    generated_at    TEXT NOT NULL,
    merged_to_skill TEXT
);
CREATE INDEX IF NOT EXISTS idx_knowledge_project ON knowledge(project);
CREATE INDEX IF NOT EXISTS idx_knowledge_session ON knowledge(session_id);

-- Links knowledge cards to the sessions they were derived from. Read by the
-- feature artifact scan (cli.py) and the dashboard's knowledge-sessions
-- endpoint, but declared nowhere - so a fresh database lacked the table and
-- those reads failed with "no such table". Written with each card (knowledge.py).
CREATE TABLE IF NOT EXISTS knowledge_sessions (
    knowledge_id INTEGER NOT NULL REFERENCES knowledge(id),
    session_id   TEXT NOT NULL REFERENCES sessions(id),
    generated_at TEXT NOT NULL,
    PRIMARY KEY (knowledge_id, session_id)
);

CREATE TABLE IF NOT EXISTS session_summaries (
    session_id             TEXT PRIMARY KEY REFERENCES sessions(id),
    sop_workflows          TEXT,
    context_to_remember    TEXT,
    effective_operations   TEXT,
    pitfalls_and_fixes     TEXT,
    wasted_actions         TEXT,
    bottlenecks            TEXT,
    efficiency_tip         TEXT,
    last_guide_attempt     TEXT,
    outcome                TEXT,
    offers                 TEXT,
    outcome_model          TEXT,
    outcome_at             TEXT,
    outcome_input_hash     TEXT,
    efficiency_score       REAL,
    think_action_ratio     REAL,
    edit_redundancy        REAL,
    loop_count             INTEGER,
    user_wait_minutes      REAL,
    memory_keywords        TEXT,
    generated_at           TEXT NOT NULL
);

-- One answer of the model, with what it read and wrote. session_stats holds the totals.
CREATE TABLE IF NOT EXISTS replies (
    session_id          TEXT NOT NULL REFERENCES sessions(id),
    reply_id            TEXT NOT NULL,
    seq                 INTEGER,  -- as in messages; NULL for OpenCode, whose calls and messages are numbered apart
    ts                  TEXT NOT NULL,
    tokens_input        INTEGER DEFAULT 0,
    tokens_output       INTEGER DEFAULT 0,
    tokens_cache_read   INTEGER DEFAULT 0,
    tokens_cache_write  INTEGER DEFAULT 0,
    model               TEXT,  -- that gave it; a session can change its model
    cost                REAL,  -- NULL where the agent reports no price
    tokens_reasoning    INTEGER DEFAULT 0,
    agent_id            TEXT,  -- the sub-agent that gave it; NULL for the session itself
    PRIMARY KEY (session_id, reply_id)
);
CREATE INDEX IF NOT EXISTS idx_replies_id ON replies(reply_id);

-- How two sessions relate (web-dashboard DSGN-EF). Neither id refers to the table sessions: a review is
-- written down when it starts, before its first answer brings the session into the database.
CREATE TABLE IF NOT EXISTS session_relations (
    session_id  TEXT NOT NULL,  -- parent: the one that started the other; adversarial: the one that argues; sibling: the smaller id
    other_id    TEXT NOT NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('parent', 'sibling', 'adversarial')),
    ts          TEXT NOT NULL,  -- since when
    known_by    TEXT NOT NULL,  -- roster, feature or command
    PRIMARY KEY (session_id, other_id, kind)
);

-- The models that sessions asked with `ww ask`, one row for each asked seat (walter-worker-swarm DSGN-AF). `session` does not
-- refer to the table sessions: a call is often stored before its session is. The last three are noted later by a command.
CREATE TABLE IF NOT EXISTS asks (
    call            TEXT NOT NULL,
    session         TEXT,
    agent           TEXT,
    role            TEXT,
    team            TEXT,
    about           TEXT,
    characters      INTEGER,  -- of the text that was sent
    seat            TEXT NOT NULL,
    tool            TEXT,
    provider        TEXT,
    model_asked     TEXT,
    model_answered  TEXT,
    level           TEXT,
    started         TEXT,
    ended           TEXT,
    found           TEXT,  -- when a call that was broken off was found to be; its end is not known
    state           TEXT NOT NULL,  -- running, done or failed
    reason          TEXT,
    seconds         INTEGER,
    tokens_in       INTEGER,
    tokens_out      INTEGER,
    points          INTEGER,
    accepted        INTEGER,
    chosen          INTEGER,
    PRIMARY KEY (call, seat)
);
CREATE INDEX IF NOT EXISTS idx_asks_session ON asks(session);
CREATE INDEX IF NOT EXISTS idx_asks_started ON asks(started);

CREATE TABLE IF NOT EXISTS graph_queries (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT REFERENCES sessions(id),
    query           TEXT NOT NULL,
    graph_hits      INTEGER DEFAULT 0,
    graph_useful    INTEGER DEFAULT 0,
    avoided_tools   TEXT,
    graph_misses    TEXT,
    ts              TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_gq_session ON graph_queries(session_id);
"""


#: How long the switch to WAL is tried, in seconds; the time SQLite itself waits for any other lock.
WAL_PATIENCE = 5


def _use_wal(conn: sqlite3.Connection) -> None:
    """Switch to WAL. When several processes open a new database at once, SQLite answers "locked" here without waiting."""
    end = time.monotonic() + WAL_PATIENCE
    while True:
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            return
        except sqlite3.OperationalError as error:
            if "locked" not in str(error) or time.monotonic() > end:
                raise
        time.sleep(0.01)


def get_db(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path else _default_db_path()
    places.mkdir(path.parent)
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    _use_wal(conn)
    conn.execute("PRAGMA foreign_keys=ON")
    # Idempotently ensure the schema exists so every entrypoint (once/daemon/
    # import/dashboard) works on a fresh DB without an explicit create-db first.
    # Every statement in SCHEMA is CREATE ... IF NOT EXISTS, so this is safe to repeat.
    conn.executescript(SCHEMA)
    # Migration: add graph_enabled column to existing databases (spec §9.5)
    _migrate_add_graph_enabled(conn)
    _migrate_add_session_name(conn)
    _migrate_add_session_link_columns(conn)
    _migrate_add_session_stat_columns(conn)
    _migrate_add_session_summary_columns(conn)
    _migrate_add_tool_call_is_error(conn)
    _migrate_add_reply_columns(conn)
    _migrate_rename_initiative_to_feature(conn)
    _migrate_worktree_projects(conn)
    _migrate_active_minutes(conn)
    conn.commit()
    return conn


def active_minutes(conn: sqlite3.Connection, session_id: str) -> int | None:
    """The minutes a session was worked in: gaps over 30 minutes between events are idle time. None without events.

    The span from first to last made a session resumed a week later read as 10,000 minutes.
    """
    return conn.execute(
        """SELECT CAST(SUM(CASE WHEN gap <= 1800 THEN gap ELSE 0 END) / 60 AS INTEGER) FROM (
               SELECT (julianday(ts) - julianday(LAG(ts) OVER (ORDER BY ts))) * 86400 AS gap
               FROM (SELECT ts FROM messages WHERE session_id = ? AND ts != ''
                     UNION ALL SELECT ts FROM tool_calls WHERE session_id = ? AND ts != ''))""",
        (session_id, session_id)).fetchone()[0]


def _migrate_active_minutes(conn: sqlite3.Connection) -> None:
    """Once for each database: sessions imported from the hooks' files had the whole span as their active time."""
    if conn.execute("PRAGMA user_version").fetchone()[0] >= 1:
        return
    for (sid,) in conn.execute("SELECT session_id FROM session_stats WHERE duration_min > 30").fetchall():
        if (active := active_minutes(conn, sid)) is not None:
            conn.execute("UPDATE session_stats SET duration_min = ? WHERE session_id = ? AND duration_min > ?", (active, sid, active))
    conn.execute("PRAGMA user_version = 1")


def _migrate_add_reply_columns(conn: sqlite3.Connection) -> None:
    existing = {row[1] for row in conn.execute("PRAGMA table_info(replies)")}
    for name, decl in (("tokens_reasoning", "INTEGER DEFAULT 0"), ("agent_id", "TEXT"), ("model", "TEXT"), ("cost", "REAL")):
        if name not in existing:
            conn.execute(f"ALTER TABLE replies ADD COLUMN {name} {decl}")


def _migrate_add_tool_call_is_error(conn: sqlite3.Connection) -> None:
    """tool_calls.is_error: 1 failed, 0 succeeded, NULL unknown (rows imported
    before the source's error flag was read). The errors page used to guess
    from whether the output text contained "error"."""
    existing = {row[1] for row in conn.execute("PRAGMA table_info(tool_calls)")}
    if "is_error" not in existing:
        conn.execute("ALTER TABLE tool_calls ADD COLUMN is_error INTEGER")


# session_summaries columns added after the table first shipped.
_SESSION_SUMMARY_COLUMNS = (
    ("last_guide_attempt", "TEXT"),
    # What the session was for and did, written by analytics/outcome.py.
    ("outcome", "TEXT"),
    ("offers", "TEXT"),  # JSON: [{"name", "question"}]
    ("outcome_model", "TEXT"),
    ("outcome_at", "TEXT"),
    ("outcome_input_hash", "TEXT"),
)


def _migrate_add_session_summary_columns(conn: sqlite3.Connection) -> None:
    """Backfill session_summaries columns on databases that predate them.

    CREATE TABLE IF NOT EXISTS never alters an existing table, so a database
    created before `last_guide_attempt` was declared never received it, and
    write_summary() then failed with "no such column: last_guide_attempt".
    """
    existing = {row[1] for row in conn.execute("PRAGMA table_info(session_summaries)")}
    for name, decl in _SESSION_SUMMARY_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE session_summaries ADD COLUMN {name} {decl}")
    conn.commit()


# Token/cost accounting on session_stats, in the order they were introduced.
_SESSION_STAT_COLUMNS = (
    ("tokens_input", "INTEGER DEFAULT 0"),
    ("tokens_output", "INTEGER DEFAULT 0"),
    ("cost", "INTEGER DEFAULT 0"),
    ("turn_count", "INTEGER DEFAULT 0"),
    ("tokens_reasoning", "INTEGER DEFAULT 0"),
    ("tokens_cache_read", "INTEGER DEFAULT 0"),
    ("tokens_cache_write", "INTEGER DEFAULT 0"),
)


def _migrate_add_session_stat_columns(conn: sqlite3.Connection) -> None:
    """Add token/cost columns to databases created before SCHEMA declared them.

    These columns existed only in long-lived databases, so a fresh install was
    missing them while the dashboard queries referenced them - query_projects
    (which serves /api/projects) failed outright with "no such column". Now that
    SCHEMA declares them, a fresh database has them already and this is a no-op.
    """
    existing = {row[1] for row in conn.execute("PRAGMA table_info(session_stats)")}
    for name, decl in _SESSION_STAT_COLUMNS:
        if name not in existing:
            conn.execute(f"ALTER TABLE session_stats ADD COLUMN {name} {decl}")
    conn.commit()


def _migrate_add_graph_enabled(conn: sqlite3.Connection) -> None:
    """Add graph_enabled column if it doesn't exist (pre-v1 databases)."""
    try:
        conn.execute("SELECT graph_enabled FROM sessions LIMIT 0")
    except sqlite3.OperationalError:
        conn.execute("ALTER TABLE sessions ADD COLUMN graph_enabled INTEGER DEFAULT 0")
        conn.commit()


def _migrate_add_session_name(conn: sqlite3.Connection) -> None:
    """sessions.name: what the agent or the user called the session, NULL when nobody named it."""
    if "name" not in {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}:
        conn.execute("ALTER TABLE sessions ADD COLUMN name TEXT")


def _migrate_add_session_link_columns(conn: sqlite3.Connection) -> None:
    """The roster (walter-worker-swarm DSGN-G): a teammate's team, its name there, and its lead's session.
    And the sessions one was forked from (web-dashboard DSGN-CO)."""
    have = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
    for column in ("team", "agent_name", "lead_session", "forked_from"):
        if column not in have:
            conn.execute(f"ALTER TABLE sessions ADD COLUMN {column} TEXT")


def _migrate_rename_initiative_to_feature(conn: sqlite3.Connection) -> None:
    """Rename sessions.initiative -> feature on pre-rename databases.

    Data is preserved in place; only the column name changes. Idempotent — a
    fresh database already has `feature`, and an already-migrated one has no
    `initiative`, so both paths are no-ops.

    Deprecated, remove after 0.2.0: by then every database has been opened
    by a version that runs this.
    """
    columns = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
    if "initiative" in columns and "feature" not in columns:
        conn.execute("ALTER TABLE sessions RENAME COLUMN initiative TO feature")
        conn.commit()


def _migrate_worktree_projects(conn: sqlite3.Connection) -> None:
    """Give the sessions recorded under <repo>-worktrees to the project <repo>.

    The name was taken from the folder below ~/project, so a repository whose
    checkouts moved into a folder of their own became a second project. Only
    read when there is nothing to rename: every connection passes here.
    """
    for table in ("sessions", "file_ops"):
        for (name,) in conn.execute(f"SELECT DISTINCT project FROM {table} WHERE project LIKE '%-worktree%'").fetchall():
            if (repo := without_container(name)) != name:
                conn.execute(f"UPDATE {table} SET project = ? WHERE project = ?", (repo, name))


def init_db(db_path: str | Path | None = None) -> sqlite3.Connection:
    conn = get_db(db_path)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def list_all_sessions(conn: sqlite3.Connection) -> list[dict]:
    """List all sessions from the analytics database."""
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM sessions ORDER BY created_at").fetchall()
    return [dict(r) for r in rows]


def get_transcript(conn: sqlite3.Connection, session_id: str) -> list[dict]:
    """Get messages for a session formatted as transcript."""
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT type as role, content FROM messages WHERE session_id = ? ORDER BY seq",
        (session_id,),
    ).fetchall()
    return [dict(r) for r in rows]
