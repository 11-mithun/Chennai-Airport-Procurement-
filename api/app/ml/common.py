import numpy as np
import torch


def seed_all(seed: int = 0) -> None:
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.set_num_threads(2)


def split3(items, seed=0, frac=(0.7, 0.15)):
    """Deterministic split of ids into train/val/test."""
    items = sorted(items)
    rng = np.random.default_rng(seed)
    perm = [items[i] for i in rng.permutation(len(items))]
    a, b = int(len(perm) * frac[0]), int(len(perm) * (frac[0] + frac[1]))
    return perm[:a], perm[a:b], perm[b:]


def auc(y, s) -> float:
    y, s = np.asarray(y), np.asarray(s)
    pos, neg = s[y == 1], s[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    ranks = np.argsort(np.argsort(np.concatenate([pos, neg]))) + 1
    return float((ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def pinball(pred, y, tau):
    d = y - pred
    return torch.maximum(tau * d, (tau - 1) * d).mean()
