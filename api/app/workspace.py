"""Reference data and helpers for the workspace tables (airline profile, fleet, parts catalog). Demo data only; nothing here feeds the ML models."""
import json

AIRCRAFT_TYPES = [
    {"code": "A319", "maker": "Airbus", "engine": "CFM56-5B / V2500", "role": "Narrow-body, short to medium range"},
    {"code": "A320ceo", "maker": "Airbus", "engine": "CFM56-5B / V2500", "role": "Narrow-body, short to medium range"},
    {"code": "A320neo", "maker": "Airbus", "engine": "LEAP-1A / PW1100G", "role": "Narrow-body, short to medium range"},
    {"code": "A321neo", "maker": "Airbus", "engine": "LEAP-1A / PW1100G", "role": "Narrow-body, medium range"},
    {"code": "B737-800", "maker": "Boeing", "engine": "CFM56-7B", "role": "Narrow-body, short to medium range"},
    {"code": "B737 MAX 8", "maker": "Boeing", "engine": "LEAP-1B", "role": "Narrow-body, short to medium range"},
    {"code": "B777-300ER", "maker": "Boeing", "engine": "GE90-115B", "role": "Wide-body, long range"},
    {"code": "B787-8", "maker": "Boeing", "engine": "GEnx-1B / Trent 1000", "role": "Wide-body, long range"},
    {"code": "ATR 72-600", "maker": "ATR", "engine": "PW127M", "role": "Turboprop, regional"},
    {"code": "DHC-8-400", "maker": "De Havilland", "engine": "PW150A", "role": "Turboprop, regional"},
    {"code": "E190", "maker": "Embraer", "engine": "CF34-10E", "role": "Regional jet"},
]
TYPE_CODES = {t["code"] for t in AIRCRAFT_TYPES}
# Suggestions for the airline field only. The person can type any name; all data in this app is simulated.
AIRLINE_SUGGESTIONS = ["Demo Airways", "IndiGo", "Air India", "Air India Express", "SpiceJet", "Akasa Air", "Alliance Air", "Star Air", "Fly91"]
DEFAULT_OPERATOR = {"airline": "Demo Airways", "iata": "DW", "icao": "DMW", "base": "MAA", "reg_prefix": "VT-"}
DEFAULT_FLEET = {"A320neo": 6, "A321neo": 2, "ATR 72-600": 3}
CATEGORIES = ["Tyres & wheels", "Brakes", "Turbine & blades", "Engine sensors", "Flight sensors & probes", "Hydraulics", "Avionics", "Landing gear",
              "Fuel system", "Electrical & lighting", "APU & air systems", "Cabin & safety"]

# category, name, part_no, aircraft types, supplier (fictional), unit price, lead days, stock, minimum
_CATALOG = [
    ("Tyres & wheels", "Main wheel tyre 46x16R20", "TW-1001", "A320neo, A321neo, A320ceo", "Coromandel Wheels & Brakes", 1450, 21, 9, 6),
    ("Tyres & wheels", "Nose wheel tyre 30x8.8R15", "TW-1002", "A320neo, A321neo, A320ceo", "Coromandel Wheels & Brakes", 620, 14, 7, 4),
    ("Tyres & wheels", "Main wheel tyre 34x9.25-18", "TW-1003", "ATR 72-600, DHC-8-400", "Coromandel Wheels & Brakes", 780, 18, 4, 4),
    ("Tyres & wheels", "Main wheel assembly (rotable)", "TW-1010", "B737-800, B737 MAX 8", "Meridian Aero Supply", 9800, 35, 2, 2),
    ("Brakes", "Carbon brake disc stack", "BR-2001", "A320neo, A321neo, A320ceo", "Coromandel Wheels & Brakes", 18500, 42, 3, 3),
    ("Brakes", "Brake wear pin kit", "BR-2002", "A320neo, A321neo, B737-800", "Coromandel Wheels & Brakes", 240, 10, 24, 10),
    ("Brakes", "Brake temperature sensor", "BR-2003", "B737-800, B737 MAX 8", "Meridian Aero Supply", 310, 12, 11, 6),
    ("Turbine & blades", "High-pressure turbine blade set", "TB-3001", "A320neo, A321neo", "Kaveri Turbine Works", 64000, 70, 1, 1),
    ("Turbine & blades", "Low-pressure turbine blade set", "TB-3002", "A320neo, A321neo", "Kaveri Turbine Works", 38000, 63, 1, 1),
    ("Turbine & blades", "Fan blade (single)", "TB-3003", "A320ceo, B737-800", "Kaveri Turbine Works", 21000, 56, 6, 4),
    ("Turbine & blades", "Compressor blade, stage 3", "TB-3004", "ATR 72-600, DHC-8-400", "Nilgiri Propulsion Parts", 5600, 40, 12, 8),
    ("Turbine & blades", "Turbine nozzle guide vane", "TB-3005", "B737-800, B737 MAX 8", "Nilgiri Propulsion Parts", 14200, 49, 3, 2),
    ("Engine sensors", "Exhaust gas temperature probe", "ES-4001", "A320neo, A321neo, A320ceo, B737-800", "Sahyadri Sensors", 880, 16, 14, 8),
    ("Engine sensors", "Fan speed (N1) sensor", "ES-4002", "A320neo, A321neo, A320ceo", "Sahyadri Sensors", 640, 14, 10, 6),
    ("Engine sensors", "Oil pressure transmitter", "ES-4003", "ATR 72-600, DHC-8-400, E190", "Sahyadri Sensors", 470, 12, 8, 5),
    ("Engine sensors", "Engine vibration sensor", "ES-4004", "A320neo, A321neo, B787-8", "Sahyadri Sensors", 1250, 20, 5, 4),
    ("Flight sensors & probes", "Pitot probe", "FS-5001", "A320neo, A321neo, A320ceo, A319", "Sahyadri Sensors", 1900, 24, 6, 4),
    ("Flight sensors & probes", "Angle-of-attack vane", "FS-5002", "A320neo, A321neo, B737-800", "Sahyadri Sensors", 2300, 28, 3, 3),
    ("Flight sensors & probes", "Static port heater", "FS-5003", "ATR 72-600, E190", "Sahyadri Sensors", 360, 14, 9, 4),
    ("Hydraulics", "Engine-driven hydraulic pump", "HY-6001", "A320neo, A321neo, A320ceo", "Meridian Aero Supply", 12600, 45, 2, 2),
    ("Hydraulics", "Actuator seal kit", "HY-6002", "A320neo, A321neo, B737-800, ATR 72-600", "Meridian Aero Supply", 190, 8, 30, 12),
    ("Hydraulics", "Hydraulic filter element", "HY-6003", "A320neo, A321neo, B737-800", "Meridian Aero Supply", 85, 7, 40, 20),
    ("Avionics", "Air data inertial reference unit", "AV-7001", "A320neo, A321neo", "Deccan Avionics", 41000, 60, 1, 1),
    ("Avionics", "Radio altimeter", "AV-7002", "A320neo, A321neo, A320ceo, B737-800", "Deccan Avionics", 6900, 35, 3, 2),
    ("Avionics", "Cockpit display unit", "AV-7003", "A320ceo, A319, B737-800", "Deccan Avionics", 15500, 50, 2, 2),
    ("Landing gear", "Shock strut seal kit", "LG-8001", "A320neo, A321neo, A320ceo", "Meridian Aero Supply", 540, 15, 8, 5),
    ("Landing gear", "Nose gear steering actuator (rotable)", "LG-8002", "A320neo, A321neo", "Meridian Aero Supply", 22800, 48, 1, 1),
    ("Landing gear", "Gear uplock hook", "LG-8003", "B737-800, B737 MAX 8", "Meridian Aero Supply", 3100, 30, 2, 2),
    ("Fuel system", "Fuel boost pump", "FU-9001", "A320neo, A321neo, A320ceo", "Nilgiri Propulsion Parts", 7400, 32, 4, 3),
    ("Fuel system", "Fuel nozzle", "FU-9002", "A320neo, A321neo, B737 MAX 8", "Nilgiri Propulsion Parts", 4200, 28, 10, 6),
    ("Fuel system", "Fuel quantity probe", "FU-9003", "ATR 72-600, DHC-8-400", "Sahyadri Sensors", 520, 14, 7, 4),
    ("Electrical & lighting", "Generator control unit", "EL-1101", "A320neo, A321neo, B737-800", "Deccan Avionics", 5200, 30, 3, 2),
    ("Electrical & lighting", "LED landing light", "EL-1102", "A320neo, A321neo, A320ceo, B737-800", "Deccan Avionics", 430, 10, 16, 8),
    ("Electrical & lighting", "Main aircraft battery", "EL-1103", "ATR 72-600, E190, A320neo", "Deccan Avionics", 1650, 21, 5, 4),
    ("APU & air systems", "APU starter motor", "AP-1201", "A320neo, A321neo, A320ceo", "Nilgiri Propulsion Parts", 9100, 38, 2, 2),
    ("APU & air systems", "Bleed air valve", "AP-1202", "A320neo, A321neo, B737-800", "Nilgiri Propulsion Parts", 6300, 33, 3, 2),
    ("APU & air systems", "Cabin pressure controller", "AP-1203", "A320neo, A321neo, B787-8", "Deccan Avionics", 11800, 44, 1, 1),
    ("Cabin & safety", "Passenger oxygen mask unit", "CS-1301", "A320neo, A321neo, A320ceo, B737-800", "Western Ghats Safety Systems", 95, 9, 60, 30),
    ("Cabin & safety", "Smoke detector", "CS-1302", "A320neo, A321neo, ATR 72-600", "Western Ghats Safety Systems", 140, 10, 22, 10),
    ("Cabin & safety", "Escape slide inspection kit", "CS-1303", "A320neo, A321neo, B737-800", "Western Ghats Safety Systems", 2800, 26, 2, 2),
]


def seed_catalog(w) -> None:
    """Fill the demo catalog once (idempotent)."""
    def _w(c):
        if c.execute("SELECT COUNT(*) FROM catalog_items").fetchone()[0]:
            return
        c.executemany("INSERT INTO catalog_items(category,name,part_no,aircraft_types,supplier,unit_price,lead_days,stock_qty,min_qty,source) VALUES (?,?,?,?,?,?,?,?,?,'demo')", _CATALOG)
    w.submit(_w)


def get_json(conn, key, default):
    r = conn.execute("SELECT value FROM runtime_state WHERE key=?", (key,)).fetchone()
    return json.loads(r[0]) if r else dict(default)


def _tail(prefix: str, n: int) -> str:
    a = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return f"{prefix}{a[(n // 676) % 26]}{a[(n // 26) % 26]}{a[n % 26]}"


def ensure_fleet(w) -> None:
    """Make the aircraft list match the fleet counts, then fit every engine to an aircraft (two per aircraft). Idempotent; adds aircraft if there are more engines than seats."""
    def _w(c):
        op = get_json(c, "operator", DEFAULT_OPERATOR); fleet = get_json(c, "fleet_types", DEFAULT_FLEET)
        c.execute("DELETE FROM engine_aircraft WHERE engine_id IN (SELECT id FROM engines WHERE status != 'active')")  # a removed engine frees its seat for its replacement
        have = {r[0]: r[1] for r in c.execute("SELECT type_code, COUNT(*) FROM aircraft GROUP BY type_code").fetchall()}
        n_all = c.execute("SELECT COUNT(*) FROM aircraft").fetchone()[0]
        for code, want in fleet.items():
            for _ in range(max(0, int(want) - have.get(code, 0))):
                c.execute("INSERT INTO aircraft(tail,type_code) VALUES (?,?)", (_tail(op["reg_prefix"], n_all + 3), code)); n_all += 1
        free = c.execute("""SELECT a.id, 2 - COUNT(ea.engine_id) seats FROM aircraft a LEFT JOIN engine_aircraft ea ON ea.aircraft_id=a.id WHERE a.status='active' GROUP BY a.id HAVING seats > 0 ORDER BY a.id""").fetchall()
        loose = [r[0] for r in c.execute("SELECT id FROM engines WHERE status='active' AND id NOT IN (SELECT engine_id FROM engine_aircraft) ORDER BY id").fetchall()]
        seats = [(r[0], s) for r in free for s in range(3 - r[1], 3)]  # positions 1..2 still open on that aircraft
        first_type = next(iter(fleet), "A320neo")
        while len(seats) < len(loose):
            n_all = c.execute("SELECT COUNT(*) FROM aircraft").fetchone()[0]
            aid = c.execute("INSERT INTO aircraft(tail,type_code) VALUES (?,?)", (_tail(op["reg_prefix"], n_all + 3), first_type)).lastrowid
            seats += [(aid, 1), (aid, 2)]
        for eid, (aid, pos) in zip(loose, seats):
            c.execute("INSERT INTO engine_aircraft(engine_id,aircraft_id,position) VALUES (?,?,?)", (eid, aid, pos))
    w.submit(_w)
