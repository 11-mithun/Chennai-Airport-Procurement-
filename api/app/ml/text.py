"""Defect-report classifier: SentencePiece tokenizer trained locally + CNN, all from scratch."""
import numpy as np
import torch
import torch.nn as nn
import sentencepiece as spm
from pathlib import Path
from ..gen.text_gen import LABELS

MAXLEN = 48


class TextCNN(nn.Module):
    def __init__(s, V, n_cls=len(LABELS), d=48, h=64, p=0.25):
        super().__init__(); s.emb = nn.Embedding(V, d, padding_idx=0); s.conv = nn.Conv1d(d, h, 3, padding=1); s.drop = nn.Dropout(p); s.out = nn.Linear(h, n_cls)

    def embed(s, ids):
        return torch.relu(s.conv(s.emb(ids).transpose(1, 2))).max(2).values

    def forward(s, ids):
        return s.out(s.drop(s.embed(ids)))


def train_tokenizer(texts, prefix: Path, vocab=250):
    corpus = prefix.with_suffix(".txt"); corpus.write_text("\n".join(texts), encoding="utf-8")
    spm.SentencePieceTrainer.train(input=str(corpus), model_prefix=str(prefix), vocab_size=vocab, model_type="unigram", character_coverage=1.0,
                                   pad_id=0, unk_id=1, bos_id=-1, eos_id=-1, hard_vocab_limit=False, minloglevel=2)
    corpus.unlink()
    return spm.SentencePieceProcessor(model_file=str(prefix) + ".model")


def encode(sp, texts):
    out = np.zeros((len(texts), MAXLEN), np.int64)
    for i, t in enumerate(texts):
        ids = sp.encode(t)[:MAXLEN]; out[i, : len(ids)] = ids
    return torch.tensor(out)


def macro_f1(y, p, k):
    f = []
    for c in range(k):
        tp = ((p == c) & (y == c)).sum(); fp = ((p == c) & (y != c)).sum(); fn = ((p != c) & (y == c)).sum()
        f.append(0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn))
    return float(np.mean(f))


def train_text(texts, labels, prefix: Path, epochs=12, seed=0):
    rng = np.random.default_rng(seed); torch.manual_seed(seed)
    y = np.array([LABELS.index(l) for l in labels]); perm = rng.permutation(len(texts))
    a, b = int(0.8 * len(perm)), int(0.9 * len(perm))
    tr, va, te = perm[:a], perm[a:b], perm[b:]
    sp = train_tokenizer([texts[i] for i in tr], prefix)
    X = encode(sp, texts); Y = torch.tensor(y)
    m = TextCNN(sp.get_piece_size()); opt = torch.optim.Adam(m.parameters(), lr=3e-3)
    best, bs = -1, None
    for _ in range(epochs):
        m.train(); p = torch.tensor(rng.permutation(tr))
        for i in range(0, len(p), 64):
            bi = p[i: i + 64]; opt.zero_grad(); nn.functional.cross_entropy(m(X[bi]), Y[bi]).backward(); opt.step()
        m.eval()
        with torch.no_grad():
            acc = float((m(X[va]).argmax(1) == Y[va]).float().mean())
        if acc > best:
            best, bs = acc, {k: v.clone() for k, v in m.state_dict().items()}
    m.load_state_dict(bs); m.eval()
    with torch.no_grad():
        pt = m(X[te]).argmax(1).numpy()
    return m, {"val_acc": best, "test_acc": float((pt == y[te]).mean()), "test_macro_f1": macro_f1(y[te], pt, len(LABELS)), "n_train": int(len(tr)),
               "majority_baseline": float(np.bincount(y[te]).max() / len(te))}
