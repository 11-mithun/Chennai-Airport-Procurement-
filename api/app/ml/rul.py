"""Remaining-useful-life models trained from scratch: LSTM, TCN, Transformer (+ MC-dropout, split-conformal intervals)."""
import numpy as np
import torch
import torch.nn as nn

CAP = 125.0


class LSTMNet(nn.Module):
    def __init__(s, d, h=48, p=0.15):
        super().__init__(); s.rnn = nn.LSTM(d, h, batch_first=True); s.drop = nn.Dropout(p); s.out = nn.Linear(h, 1)

    def forward(s, x):
        o, _ = s.rnn(x); return s.out(s.drop(o[:, -1])).squeeze(-1)


class TCN(nn.Module):
    def __init__(s, d, h=48, p=0.15):
        super().__init__()
        L, c = [], d
        for dil in (1, 2, 4):
            L += [nn.Conv1d(c, h, 3, padding=dil, dilation=dil), nn.ReLU(), nn.Dropout(p)]; c = h
        s.net = nn.Sequential(*L); s.out = nn.Linear(h, 1)

    def forward(s, x):
        return s.out(s.net(x.transpose(1, 2)).mean(2)).squeeze(-1)


class TransformerNet(nn.Module):
    def __init__(s, d, m=32, p=0.15, win=30):
        super().__init__()
        s.inp = nn.Linear(d, m); s.pos = nn.Parameter(torch.zeros(1, win, m))
        s.enc = nn.TransformerEncoder(nn.TransformerEncoderLayer(m, 4, 64, p, batch_first=True), 2)
        s.out = nn.Linear(m, 1)

    def forward(s, x):
        return s.out(s.enc(s.inp(x) + s.pos[:, : x.shape[1]]).mean(1)).squeeze(-1)


ARCHS = {"lstm": LSTMNet, "tcn": TCN, "transformer": TransformerNet}


def metrics(y, p):
    d = np.asarray(p) - np.asarray(y)
    score = np.where(d < 0, np.exp(-d / 13) - 1, np.exp(d / 10) - 1).sum()  # NASA C-MAPSS asymmetric score
    return {"rmse": float(np.sqrt((d ** 2).mean())), "mae": float(np.abs(d).mean()), "cmapss_score": float(score)}


def train(arch, Xtr, ytr, Xva, yva, epochs=12, seed=0, lr=2e-3):
    torch.manual_seed(seed)
    model = ARCHS[arch](Xtr.shape[2])
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    Xt, yt = torch.tensor(Xtr), torch.tensor(ytr / CAP)
    Xv = torch.tensor(Xva)
    best, best_state, hist = 1e9, None, []
    for ep in range(epochs):
        model.train()
        perm = torch.randperm(len(Xt))
        for i in range(0, len(Xt), 128):
            b = perm[i: i + 128]
            opt.zero_grad(); loss = nn.functional.huber_loss(model(Xt[b]), yt[b], delta=0.2); loss.backward(); opt.step()
        model.eval()
        with torch.no_grad():
            r = float(np.sqrt(((model(Xv).numpy() * CAP - yva) ** 2).mean()))
        hist.append(r)
        if r < best:
            best, best_state = r, {k: v.clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    return model, {"val_rmse": best, "history": hist}


def predict(model, X, mc=0):
    """Point prediction, or MC-dropout (mean, std) when mc>0."""
    X = torch.tensor(X)
    if mc <= 0:
        model.eval()
        with torch.no_grad():
            return model(X).numpy() * CAP
    model.train()  # dropout on
    with torch.no_grad():
        draws = np.stack([model(X).numpy() * CAP for _ in range(mc)])
    model.eval()
    return draws.mean(0), draws.std(0)


def conformal_q(model, Xcal, ycal, alpha=0.1):
    """Split-conformal half-width: the (1-alpha) finite-sample quantile of |residual| on a calibration set."""
    r = np.abs(predict(model, Xcal) - ycal)
    k = int(np.ceil((len(r) + 1) * (1 - alpha))) - 1
    return float(np.sort(r)[min(k, len(r) - 1)])
