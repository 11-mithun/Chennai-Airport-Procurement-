CREATE TABLE IF NOT EXISTS order_recs (
  id INTEGER PRIMARY KEY AUTOINCREMENT, engine_id INTEGER NOT NULL REFERENCES engines(id), part_id INTEGER NOT NULL REFERENCES parts(id),
  supplier_id INTEGER NOT NULL REFERENCES suppliers(id), qty INTEGER NOT NULL DEFAULT 1, day INTEGER NOT NULL,
  rul_mean REAL, rul_lo REAL, rul_hi REAL, lead_p10 REAL, lead_p50 REAL, lead_p90 REAL, reliability REAL,
  wait_days INTEGER, gap_quantile_days REAL, p_aog_now REAL, tau REAL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','approved','deferred','rejected','split')),
  decided_by TEXT, decided_day INTEGER, po_ids TEXT NOT NULL DEFAULT '[]', note TEXT,
  UNIQUE(engine_id, part_id)
);
CREATE TABLE IF NOT EXISTS engine_tags (id INTEGER PRIMARY KEY AUTOINCREMENT, engine_id INTEGER NOT NULL REFERENCES engines(id), day INTEGER NOT NULL, tag TEXT NOT NULL, actor TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS inventory_moves (id INTEGER PRIMARY KEY AUTOINCREMENT, part_id INTEGER NOT NULL REFERENCES parts(id), kind TEXT NOT NULL CHECK (kind IN ('issue','receive')), qty INTEGER NOT NULL CHECK (qty > 0), actor TEXT NOT NULL, day INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS link_labels (parent_id INTEGER NOT NULL, child_id INTEGER NOT NULL, label TEXT NOT NULL CHECK (label IN ('confirmed','rejected')), actor TEXT NOT NULL, day INTEGER NOT NULL, PRIMARY KEY (parent_id, child_id));
CREATE TABLE IF NOT EXISTS shortlist (supplier_id INTEGER NOT NULL REFERENCES suppliers(id), part_id INTEGER NOT NULL REFERENCES parts(id), actor TEXT NOT NULL, PRIMARY KEY (supplier_id, part_id));
CREATE INDEX IF NOT EXISTS idx_pred_entity ON predictions(model, entity, day);
CREATE INDEX IF NOT EXISTS idx_events_type ON events(type, id);
