-- Workspace tables: who the app is used by (airline, fleet), what the team does (tasks, purchase requests) and a parts catalog.
-- None of these tables feed the machine-learning models; they hold user input and demo reference data only.
CREATE TABLE IF NOT EXISTS aircraft (
  id INTEGER PRIMARY KEY AUTOINCREMENT, tail TEXT NOT NULL UNIQUE, type_code TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active'
);
CREATE TABLE IF NOT EXISTS engine_aircraft (
  engine_id INTEGER PRIMARY KEY REFERENCES engines(id), aircraft_id INTEGER NOT NULL REFERENCES aircraft(id), position INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, note TEXT, priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('low','normal','high')),
  due_day INTEGER, done INTEGER NOT NULL DEFAULT 0, done_day INTEGER, created_by TEXT NOT NULL, created_day INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS catalog_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT, category TEXT NOT NULL, name TEXT NOT NULL, part_no TEXT NOT NULL UNIQUE, aircraft_types TEXT NOT NULL DEFAULT '',
  supplier TEXT NOT NULL, unit_price REAL NOT NULL CHECK (unit_price >= 0), lead_days INTEGER NOT NULL CHECK (lead_days >= 0),
  stock_qty INTEGER NOT NULL DEFAULT 0 CHECK (stock_qty >= 0), min_qty INTEGER NOT NULL DEFAULT 0 CHECK (min_qty >= 0),
  source TEXT NOT NULL DEFAULT 'demo' CHECK (source IN ('demo','user')), created_by TEXT
);
CREATE TABLE IF NOT EXISTS part_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT, item_id INTEGER NOT NULL REFERENCES catalog_items(id), qty INTEGER NOT NULL CHECK (qty > 0),
  needed_by_day INTEGER, priority TEXT NOT NULL DEFAULT 'normal' CHECK (priority IN ('low','normal','high')),
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','approved','ordered','received','rejected','cancelled')),
  note TEXT, requested_by TEXT NOT NULL, created_day INTEGER NOT NULL, decided_by TEXT, decided_day INTEGER
);
