"""Loader for real NASA C-MAPSS files (train_FD00x.txt) placed in api/data_public/. See scripts/fetch_public.py."""
from pathlib import Path
import numpy as np

# 14 informative sensors (1-based sensor ids) conventionally kept for C-MAPSS
KEEP = [2, 3, 4, 7, 8, 9, 11, 12, 13, 14, 15, 17, 20, 21]


def load_units(path: Path):
    raw = np.loadtxt(path)
    units = []
    for uid in np.unique(raw[:, 0]):
        u = raw[raw[:, 0] == uid]
        cols = [2, 3, 4] + [4 + s for s in KEEP]  # op1..3 then sensors (col index = 4 + sensor_id)
        units.append(u[:, cols])
    return units


def find_public(dir_: Path):
    f = sorted(dir_.glob("train_FD00*.txt"))
    return f[0] if f else None
