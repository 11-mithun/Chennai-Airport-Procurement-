
CREATE TABLE IF NOT EXISTS engines (
  id INTEGER PRIMARY KEY AUTOINCREMENT, serial TEXT NOT NULL UNIQUE, family TEXT NOT NULL,
  start_day INTEGER NOT NULL, cycle INTEGER NOT NULL DEFAULT 0,
  fail_cycle INTEGER NOT NULL, -- generator-private ground truth; NEVER exposed by the API; used as RUL label for training
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','removed')),
  source TEXT NOT NULL DEFAULT 'generated'
);
CREATE TABLE IF NOT EXISTS sensor_readings (
  engine_id INTEGER NOT NULL REFERENCES engines(id), cycle INTEGER NOT NULL, day INTEGER NOT NULL,
  op1 REAL NOT NULL, op2 REAL NOT NULL, op3 REAL NOT NULL, s1 REAL NOT NULL,s2 REAL NOT NULL,s3 REAL NOT NULL,s4 REAL NOT NULL,s5 REAL NOT NULL,s6 REAL NOT NULL,s7 REAL NOT NULL,s8 REAL NOT NULL,s9 REAL NOT NULL,s10 REAL NOT NULL,s11 REAL NOT NULL,s12 REAL NOT NULL,s13 REAL NOT NULL,s14 REAL NOT NULL,
  PRIMARY KEY (engine_id, cycle)
);
CREATE TABLE IF NOT EXISTS parts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, part_no TEXT NOT NULL UNIQUE, family TEXT NOT NULL,
  criticality INTEGER NOT NULL CHECK (criticality BETWEEN 1 AND 5), unit_cost REAL NOT NULL,
  is_rotable INTEGER NOT NULL, shelf_life_days INTEGER, source TEXT NOT NULL DEFAULT 'generated'
);
CREATE TABLE IF NOT EXISTS suppliers (
  id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, region TEXT NOT NULL, tier INTEGER NOT NULL,
  base_lead_days REAL NOT NULL,
  gen_sigma REAL NOT NULL, gen_delay_p REAL NOT NULL, gen_delay_scale REAL NOT NULL,
  gen_defect_p REAL NOT NULL DEFAULT 0.05, gen_mode_mix TEXT NOT NULL DEFAULT '[]', -- hidden generator truth
  source TEXT NOT NULL DEFAULT 'generated'
);
CREATE TABLE IF NOT EXISTS supplier_parts (
  supplier_id INTEGER NOT NULL REFERENCES suppliers(id), part_id INTEGER NOT NULL REFERENCES parts(id),
  unit_price REAL NOT NULL, PRIMARY KEY (supplier_id, part_id)
);
CREATE TABLE IF NOT EXISTS pos (
  id INTEGER PRIMARY KEY AUTOINCREMENT, part_id INTEGER NOT NULL REFERENCES parts(id),
  supplier_id INTEGER NOT NULL REFERENCES suppliers(id), engine_id INTEGER REFERENCES engines(id),
  qty INTEGER NOT NULL, unit_price REAL NOT NULL, created_day INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open','received','cancelled')),
  origin TEXT NOT NULL DEFAULT 'generator' CHECK (origin IN ('generator','user','model')),
  source TEXT NOT NULL DEFAULT 'generated'
);
CREATE TABLE IF NOT EXISTS shipments (
  id INTEGER PRIMARY KEY AUTOINCREMENT, po_id INTEGER NOT NULL UNIQUE REFERENCES pos(id), mode TEXT NOT NULL CHECK (mode IN ('air','sea','road')),
  dispatch_day INTEGER NOT NULL, promised_day INTEGER NOT NULL,
  gen_actual_day INTEGER NOT NULL, gen_cause TEXT NOT NULL DEFAULT 'none', -- hidden truth, never exposed; revealed only on delivery
  status TEXT NOT NULL DEFAULT 'in_transit' CHECK (status IN ('in_transit','delivered')),
  source TEXT NOT NULL DEFAULT 'generated'
);
CREATE TABLE IF NOT EXISTS receipts (
  id INTEGER PRIMARY KEY AUTOINCREMENT, po_id INTEGER NOT NULL UNIQUE REFERENCES pos(id), received_day INTEGER NOT NULL,
  lead_days INTEGER NOT NULL, delay_cause TEXT NOT NULL CHECK (delay_cause IN ('none','supplier','customs','transport','documentation')),
  source TEXT NOT NULL DEFAULT 'generated'
);
CREATE TABLE IF NOT EXISTS price_series (
  commodity TEXT NOT NULL, day INTEGER NOT NULL, price REAL NOT NULL, source TEXT NOT NULL DEFAULT 'generated',
  PRIMARY KEY (commodity, day)
);
CREATE TABLE IF NOT EXISTS predictions (
  id INTEGER PRIMARY KEY AUTOINCREMENT, model TEXT NOT NULL, entity TEXT NOT NULL, day INTEGER NOT NULL, payload TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS model_registry (
  id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, version INTEGER NOT NULL, path TEXT NOT NULL, metrics TEXT NOT NULL,
  stage TEXT NOT NULL DEFAULT 'candidate' CHECK (stage IN ('candidate','production','archived')), created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
  UNIQUE(name, version)
);
CREATE INDEX IF NOT EXISTS idx_sensor_day ON sensor_readings(day);
CREATE INDEX IF NOT EXISTS idx_ship_due ON shipments(status, gen_actual_day);

CREATE TABLE IF NOT EXISTS supplier_links (
  parent_id INTEGER NOT NULL REFERENCES suppliers(id), child_id INTEGER NOT NULL REFERENCES suppliers(id),
  observed INTEGER NOT NULL, -- 1 = known to the buyer; 0 = hidden sub-tier dependency (generator truth, never exposed)
  PRIMARY KEY (parent_id, child_id)
);
CREATE TABLE IF NOT EXISTS sdr_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, day INTEGER NOT NULL, supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
  part_id INTEGER NOT NULL REFERENCES parts(id), text TEXT NOT NULL, gen_label TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'generated'
);
CREATE INDEX IF NOT EXISTS idx_sdr_day ON sdr_reports(day);
