-- Phase 6 tables. Observable columns only: no hidden generator truth is stored here.
CREATE TABLE IF NOT EXISTS rotable_repairs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, part_id INTEGER NOT NULL REFERENCES parts(id), shop TEXT NOT NULL,
  removed_day INTEGER NOT NULL, returned_day INTEGER, source TEXT NOT NULL DEFAULT 'generated'
);
CREATE INDEX IF NOT EXISTS idx_repairs_part ON rotable_repairs(part_id);
CREATE TABLE IF NOT EXISTS interchange_labels (
  part_a INTEGER NOT NULL REFERENCES parts(id), part_b INTEGER NOT NULL REFERENCES parts(id),
  label TEXT NOT NULL CHECK (label IN ('confirmed','rejected')), actor TEXT NOT NULL, day INTEGER NOT NULL, PRIMARY KEY (part_a, part_b)
);
CREATE TABLE IF NOT EXISTS port_series (day INTEGER NOT NULL, port TEXT NOT NULL, queue_days REAL NOT NULL, source TEXT NOT NULL DEFAULT 'generated', PRIMARY KEY (day, port));
CREATE TABLE IF NOT EXISTS cert_checks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER NOT NULL, actor TEXT NOT NULL, po_id INTEGER NOT NULL REFERENCES pos(id), ocr_text TEXT NOT NULL,
  fields TEXT NOT NULL, suspect_score REAL NOT NULL, verdict TEXT NOT NULL CHECK (verdict IN ('ok','review','suspect'))
);
CREATE TABLE IF NOT EXISTS fx_series (day INTEGER PRIMARY KEY, rate REAL NOT NULL, source TEXT NOT NULL DEFAULT 'generated');
