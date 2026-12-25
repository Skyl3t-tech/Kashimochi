"""Format 2: the job runner's table (spec §3; R2 made it with CREATE IF NOT EXISTS, which stays harmless)."""


def up(db, ctx):
    db.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, song TEXT, step TEXT, resource TEXT, state TEXT, "
               "attempt INTEGER DEFAULT 0, run INTEGER DEFAULT 0, tier TEXT, progress REAL DEFAULT 0, eta_s REAL DEFAULT -1, "
               "error TEXT, pid INTEGER DEFAULT 0, args TEXT, created REAL, updated REAL)")
