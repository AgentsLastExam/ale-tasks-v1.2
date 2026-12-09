"""A direct per-month CNN, trained live with PyTorch Lightning: the model Kimi K3 trained in v1.1
(v1.1 reward 0.25, the constant map's), here fitted on every training month with no held-out
split or early stopping.

Each month's five forcing maps (CO2, SO2, CH4, BC, rsdt, z-scored with training statistics) go
through four convolutions (5 -> 32 -> 32 -> 16 -> 2 channels, 3x3, 3x3, 3x3, 1x1, ReLU) to the
z-scored tas and pr maps; Adam at 1e-3, MSE, batch 32, 60 epochs, seed 42; pr clipped at 0.
The model sees no position and no time, so it learns each cell's climate only through what the
forcing maps encode. solve.py (the reference pipeline, copied) builds the tensors and writes the
six files.

usage: python train_cnn.py
"""

import numpy as np
import torch

import lightning as L
import solve

torch.manual_seed(42)
np.random.seed(42)
torch.set_num_threads(4)

ds = solve.load()
X = np.concatenate([solve.inputs(ds, s) for s in solve.TRAIN_SSPS])
Y = np.concatenate([solve.outputs(ds, s) for s in solve.TRAIN_SSPS])
Xt = solve.inputs(ds, "ssp245", solve.TEST)
in_mean, in_std = X.mean(axis=(0, 2, 3), keepdims=True), X.std(axis=(0, 2, 3), keepdims=True)
out_mean, out_std = Y.mean(axis=(0, 2, 3), keepdims=True), Y.std(axis=(0, 2, 3), keepdims=True)
Xn = torch.from_numpy(((X - in_mean) / in_std).astype(np.float32))
Yn = torch.from_numpy(((Y - out_mean) / out_std).astype(np.float32))
Xtn = torch.from_numpy(((Xt - in_mean) / in_std).astype(np.float32))


class CNN(L.LightningModule):
    def __init__(self):
        super().__init__()
        self.net = torch.nn.Sequential(
            torch.nn.Conv2d(5, 32, 3, padding=1), torch.nn.ReLU(),
            torch.nn.Conv2d(32, 32, 3, padding=1), torch.nn.ReLU(),
            torch.nn.Conv2d(32, 16, 3, padding=1), torch.nn.ReLU(),
            torch.nn.Conv2d(16, 2, 1),
        )

    def forward(self, x):
        return self.net(x)

    def training_step(self, batch, _):
        xb, yb = batch
        return torch.nn.functional.mse_loss(self(xb), yb)

    def configure_optimizers(self):
        return torch.optim.Adam(self.parameters(), lr=1e-3)


model = CNN()
loader = torch.utils.data.DataLoader(torch.utils.data.TensorDataset(Xn, Yn), batch_size=32, shuffle=True)
L.Trainer(max_epochs=60, accelerator="cpu", logger=False, enable_checkpointing=False,
          enable_progress_bar=False, enable_model_summary=False, default_root_dir="/tmp/cnn").fit(model, loader)
model.eval()
with torch.no_grad():
    fit = float(torch.nn.functional.mse_loss(model(Xn), Yn))
    pred = model(Xtn).numpy() * out_std + out_mean
pred[:, 1] = np.clip(pred[:, 1], 0.0, None)
print(f"training MSE (z-scored) {fit:.4f}; prediction tas mean {pred[:, 0].mean():.3f} K")
np.save("/tmp/cnn_predictions.npy", pred.astype(np.float32))
