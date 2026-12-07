-- Local state (GEN-10). Each entity is stored as its JSON document (`data`);
-- the other columns are copies of the fields used as filters.

PRAGMA user_version = 1;

CREATE TABLE IF NOT EXISTS books (
    slug     TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    state    TEXT NOT NULL,
    sha256   TEXT NOT NULL,
    data     TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS books_owner_state ON books (owner_id, state);
CREATE INDEX IF NOT EXISTS books_owner_sha256 ON books (owner_id, sha256);

CREATE TABLE IF NOT EXISTS jobs (
    id     TEXT PRIMARY KEY,
    slug   TEXT NOT NULL,
    status TEXT NOT NULL,
    data   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_slug_status ON jobs (slug, status);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs (status);

CREATE TABLE IF NOT EXISTS requests (
    id      TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    status  TEXT NOT NULL,
    data    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS requests_user_status ON requests (user_id, status);

CREATE TABLE IF NOT EXISTS users (
    id   TEXT PRIMARY KEY,
    data TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS translation_profiles (
    id    TEXT PRIMARY KEY,
    owner TEXT NOT NULL,
    data  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS translation_profiles_owner ON translation_profiles (owner);

-- DATA-13: singleton, always the row with id = 'default'.
CREATE TABLE IF NOT EXISTS admin_defaults (
    id   TEXT PRIMARY KEY,
    data TEXT NOT NULL
);
