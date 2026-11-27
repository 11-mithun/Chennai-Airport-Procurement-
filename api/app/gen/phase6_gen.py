"""Phase 6 data bootstrap (GENERATED, labelled source='generated'): rotable repair history. Only observable dates are stored; shop speeds are
hidden generator parameters that the turnaround model must learn from censored data."""
import numpy as np

SHOPS = ["Shop A", "Shop B", "Shop C"]


def ensure_repairs(w, conn, today: int, seed: int = 0) -> int:
    if conn.execute("SELECT COUNT(*) FROM rotable_repairs").fetchone()[0]:
        return 0
    rng = np.random.default_rng(seed + 606); rows = []
    shop_mu = {s: np.log(m) for s, m in zip(SHOPS, (18.0, 27.0, 40.0))}
    for p in conn.execute("SELECT id FROM parts WHERE is_rotable=1 ORDER BY id").fetchall():
        eff = rng.normal(0, 0.2); t = float(rng.exponential(25))
        while t < today:
            s = SHOPS[int(rng.integers(len(SHOPS)))]; tat = float(np.exp(shop_mu[s] + eff + rng.normal(0, 0.35))); r = int(t) + max(int(round(tat)), 1)
            rows.append((p[0], s, int(t), r if r <= today else None)); t += rng.exponential(55)
    w.submit(lambda c: c.executemany("INSERT INTO rotable_repairs(part_id,shop,removed_day,returned_day) VALUES (?,?,?,?)", rows))
    return len(rows)


PORTS = ["Chennai Port", "Ennore Port", "MAA Air Cargo"]


def ensure_ports(w, conn, today: int, seed: int = 0) -> int:
    """Daily queue (days of waiting) per gateway: AR(1) + weekly cycle + occasional surge shocks. GENERATED, labelled."""
    if conn.execute("SELECT COUNT(*) FROM port_series").fetchone()[0]:
        return 0
    rng = np.random.default_rng(seed + 707); rows = []
    for k, port in enumerate(PORTS):
        base, x = (3.0, 2.0, 1.0)[k], 0.0
        for d in range(max(today, 120) + 1):
            x = 0.9 * x + rng.normal(0, 0.35) + (rng.exponential(2.0) if rng.random() < 0.015 else 0.0)
            rows.append((d, port, float(max(0.2, base + 0.4 * np.sin(2 * np.pi * d / 7 + k) + x))))
    w.submit(lambda c: c.executemany("INSERT INTO port_series(day,port,queue_days) VALUES (?,?,?)", rows))
    return len(rows)


def ensure_fx(w, conn, today: int, seed: int = 0) -> int:
    """INR per USD, GENERATED: geometric random walk (small upward drift, ~0.3%/day vol, occasional jumps). Starts near 84."""
    if conn.execute("SELECT COUNT(*) FROM fx_series").fetchone()[0]:
        return 0
    rng = np.random.default_rng(seed + 808); x = 84.0; rows = []
    for d in range(max(today, 120) + 1):
        x *= float(np.exp(0.0001 + rng.normal(0, 0.003) + (rng.normal(0, 0.012) if rng.random() < 0.01 else 0.0))); rows.append((d, float(x)))
    w.submit(lambda c: c.executemany("INSERT INTO fx_series(day,rate) VALUES (?,?)", rows))
    return len(rows)
