SCHEMA = """
CREATE TABLE IF NOT EXISTS subjects (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER NOT NULL REFERENCES subjects(id),
    day TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK (minutes BETWEEN 1 AND 1440),
    note TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS sessions_by_day ON sessions(day);
"""

FILTER = """
FROM sessions AS s
JOIN subjects AS p ON p.id = s.subject_id
WHERE (:start IS NULL OR s.day >= :start)
  AND (:end IS NULL OR s.day <= :end)
  AND (:subject IS NULL OR p.name_key = :subject)
"""

WEEK_START = "date(s.day, 'weekday 0', '-6 days')"


def subject_key(name):
    return " ".join(name.split()).casefold()


def subject_id(db, name):
    key = subject_key(name)
    db.execute(
        "INSERT INTO subjects (name, name_key) VALUES (?, ?) "
        "ON CONFLICT(name_key) DO NOTHING",
        (" ".join(name.split()), key),
    )
    return db.execute(
        "SELECT id FROM subjects WHERE name_key = ?", (key,)
    ).fetchone()[0]


def add_session(db, subject, day, minutes, note):
    return db.execute(
        "INSERT INTO sessions (subject_id, day, minutes, note) VALUES (?, ?, ?, ?)",
        (subject_id(db, subject), day, minutes, note),
    ).lastrowid


def edit_session(db, session_id, subject, day, minutes, note):
    new_subject_id = subject_id(db, subject) if subject is not None else None
    return db.execute(
        "UPDATE sessions SET subject_id = COALESCE(?, subject_id), "
        "day = COALESCE(?, day), minutes = COALESCE(?, minutes), note = COALESCE(?, note) "
        "WHERE id = ?",
        (new_subject_id, day, minutes, note, session_id),
    ).rowcount == 1


def delete_session(db, session_id):
    return db.execute(
        "DELETE FROM sessions WHERE id = ?", (session_id,)
    ).rowcount == 1


def sessions(db, filters):
    return db.execute(
        "SELECT s.id, s.day, p.name, s.minutes, s.note "
        + FILTER
        + " ORDER BY s.day DESC, s.id DESC",
        filters,
    )


def report(db, filters, group):
    if group == "week":
        label, key, order = WEEK_START, "label", "label"
    else:
        label, key, order = "p.name", "p.id", "total DESC, p.name_key"

    return db.execute(
        f"SELECT {label} AS label, COUNT(*) AS amount, SUM(s.minutes) AS total "
        + FILTER
        + f" GROUP BY {key} ORDER BY {order}",
        filters,
    )
