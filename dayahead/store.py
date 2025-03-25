"""SQLite schedule store. A run for an issue date replaces everything that
earlier runs wrote for the same (issue date, meter) inside one transaction,
so reruns never leave duplicate keys."""
import json
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS schedules (
    issue_date TEXT NOT NULL, meter_id TEXT NOT NULL, target_hour INTEGER NOT NULL,
    horizon INTEGER NOT NULL, point REAL, lo REAL, hi REAL, method TEXT NOT NULL, run_id TEXT NOT NULL,
    PRIMARY KEY (issue_date, meter_id, target_hour));
CREATE TABLE IF NOT EXISTS issue_status (
    issue_date TEXT NOT NULL, meter_id TEXT NOT NULL, site_id TEXT NOT NULL, status TEXT NOT NULL,
    method TEXT, reason TEXT, weather_missing INTEGER, scale REAL, run_id TEXT NOT NULL,
    PRIMARY KEY (issue_date, meter_id));
CREATE TABLE IF NOT EXISTS candidates (
    issue_date TEXT NOT NULL, meter_id TEXT NOT NULL, target_hour INTEGER NOT NULL,
    model REAL, baseline REAL, PRIMARY KEY (issue_date, meter_id, target_hour));
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY, issue_date TEXT NOT NULL, as_of_hour INTEGER NOT NULL, kind TEXT NOT NULL,
    counts TEXT NOT NULL, alerts TEXT NOT NULL, gate TEXT NOT NULL);
"""


class Store:
    def __init__(self, path):
        self.con = sqlite3.connect(str(path))
        self.con.executescript(SCHEMA)

    def write_issue(self, issue_date, meters, schedule_rows, status_rows, candidate_rows, run):
        """Replace this issue's rows for `meters` and record the run."""
        with self.con:  # one transaction
            for table in ("schedules", "issue_status", "candidates"):
                self.con.executemany(f"DELETE FROM {table} WHERE issue_date = ? AND meter_id = ?",
                                     [(issue_date, m) for m in meters])
            self.con.executemany("INSERT INTO schedules VALUES (?,?,?,?,?,?,?,?,?)", schedule_rows)
            self.con.executemany("INSERT INTO issue_status VALUES (?,?,?,?,?,?,?,?,?)", status_rows)
            self.con.executemany("INSERT INTO candidates VALUES (?,?,?,?,?)", candidate_rows)
            self.con.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?,?)",
                             (run["run_id"], issue_date, run["as_of_hour"], run["kind"], json.dumps(run["counts"]),
                              json.dumps(run["alerts"]), json.dumps(run["gate"])))

    def candidates(self, issue_dates, meters):
        q = ("SELECT issue_date, meter_id, target_hour, model, baseline FROM candidates WHERE issue_date IN (%s) "
             "AND meter_id IN (%s)" % (",".join("?" * len(issue_dates)), ",".join("?" * len(meters))))
        return self.con.execute(q, list(issue_dates) + list(meters)).fetchall()

    def duplicate_keys(self):
        q = """SELECT COUNT(*) FROM (SELECT issue_date, meter_id, target_hour, COUNT(*) c FROM schedules
               GROUP BY 1, 2, 3 HAVING c > 1)"""
        return self.con.execute(q).fetchone()[0]

    def close(self):
        self.con.close()
