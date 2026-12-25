"""Fit tiny models on independent opening splits and export the search weights."""

from pathlib import Path
import sys

import numpy as np
import torch
from torch import nn

work = Path(__file__).resolve().parents[2] / "build/lab"
torch.set_num_threads(1)


def examples(group, kind):
    file = "audit.txt" if kind == "R" else "collect.txt"
    with (work / group / file).open() as stream:
        for line in stream:
            if line.endswith("\n") and line.startswith(kind + " "):
                yield line[2:]


def fit(model, x, y, loss, epochs):
    optimizer = torch.optim.Adam(model.parameters(), lr=0.005)
    for _ in range(epochs):
        for batch in torch.randperm(len(x)).split(1024):
            optimizer.zero_grad()
            error = loss(model(x[batch]).flatten(), y[batch])
            error.backward()
            optimizer.step()


def classifier(name, kind):
    def data(group):
        rows = torch.from_numpy(np.loadtxt(examples(group, kind), dtype=np.float32))
        if kind == "P":
            # History was updated by the search before logging its winner.
            # Mask it completely to avoid leaking the label.
            rows[:, 2] = 0
        return rows[:, 1:], rows[:, 0]

    x, y = data("train")
    vx, vy = data("validation")
    model = nn.Sequential(nn.Linear(12, 8), nn.ReLU(), nn.Linear(8, 1))
    # Weight rare positive examples equally with negatives. Outputs are ranks.
    fit(model, x, y, nn.BCEWithLogitsLoss(pos_weight=(1 - y.mean()) / y.mean()), 12)
    scores = model(vx).detach().flatten()
    threshold = torch.quantile(model(x).detach(), 0.9)
    chosen = scores >= threshold
    print(
        name,
        "training",
        len(y),
        "validation",
        int(vy.sum()),
        "/",
        len(vy),
        "above threshold",
        int(vy[chosen].sum()),
        "/",
        int(chosen.sum()),
    )
    weights = torch.cat(
        [p.detach().flatten() for p in model.parameters()] + [threshold.view(1)]
    )
    np.savetxt(work / "test" / (name + ".weights"), weights.numpy(), fmt="%.9g")


def evaluator():
    # Keep one example per input. 12 piece types x 64 squares and a turn bit.
    def positions(group):
        return {
            key: int(score)
            for score, key in (row.split() for row in examples(group, "E"))
            if abs(int(score)) < 1500
        }

    train = positions("train")
    val = {k: v for k, v in positions("validation").items() if k not in train}
    material = np.array(
        [0, 100, 320, 330, 500, 900, 0, -100, -320, -330, -500, -900, 0]
    )

    def inputs(rows):
        raw = np.frombuffer("".join(rows).encode(), np.uint8).reshape(-1, 65)
        pcs = raw[:, 1:].astype(np.int32) - ord("A")
        # Index 769 pads empty squares and white-to-move.
        squares = np.where(pcs, (pcs - 1) * 64 + np.arange(64), 769)
        turn = np.where(raw[:, :1] == ord("1"), 768, 769)
        ids = torch.from_numpy(np.hstack((squares, turn)))
        return (
            ids,
            torch.Tensor(material[pcs].sum(1)),
            torch.Tensor(list(rows.values())),
        )

    x, mat, y = inputs(train)
    vx, vmat, vy = inputs(val)
    scale = mat.dot(y) / mat.dot(mat)
    layer = nn.EmbeddingBag(770, 32, mode="sum", padding_idx=769)
    nn.init.normal_(layer.weight, std=0.025)
    with torch.no_grad():
        layer.weight[769].zero_()
    model = nn.Sequential(layer, nn.ReLU(), nn.Linear(32, 1))
    fit(model, x, (y - scale * mat) / 100, nn.SmoothL1Loss(), 5)
    with torch.no_grad():
        residual = vy - scale * vmat
        pred = model(vx).flatten() * 100
        print(
            "NNUE",
            len(y),
            len(vy),
            "material scale",
            scale.item(),
            "material MAE",
            residual.abs().mean().item(),
            "network MAE",
            (pred - residual).abs().mean().item(),
        )
        # Verify incremental updates against a fresh accumulator.
        a = layer(vx[:256])
        b = layer(vx[1:257])
        changed = vx[:256] != vx[1:257]
        i, j = changed.nonzero(as_tuple=True)
        a.index_add_(0, i, layer.weight[vx[i + 1, j]] - layer.weight[vx[i, j]])
        torch.testing.assert_close(a, b, atol=1e-5, rtol=1e-5)
        torch.save(dict(scale=scale, weights=model.state_dict()), work / "tiny.pt")


if __name__ == "__main__":
    (work / "test").mkdir(exist_ok=True)
    for name in sys.argv[1:] or ["policy", "risk", "nnue"]:
        torch.manual_seed(727)
        if name == "nnue":
            evaluator()
        else:
            classifier(name, {"policy": "P", "risk": "R"}[name])
