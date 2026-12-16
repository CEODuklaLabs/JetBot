"""Fine-tune the pretrained network on the checked frames: python -m tools.train [data]

Writes models/blocker.onnx and the thresholds chosen on the tuning part.
"""

import copy
import json
import os
import sys

import cv2
import numpy as np
import torch
from torch import nn

from jetbot_web.detector import Detection
from jetbot_web.netdetector import preprocess
from tools.dataset import examples, mirror
from tools.evaluate import MODEL, THRESHOLDS, choose_threshold, count, predict, report
from tools.model import build, export

BATCH = 32


def augment(image, rng):
	"""Other light, colour and sharpness. No shifts: they would change the labels."""
	gain = rng.uniform(0.6, 1.4) * rng.uniform(0.85, 1.15, 3)
	image = np.clip(image * gain, 0, 255).astype(np.uint8)
	if rng.random() < 0.3:
		size = int(rng.choice((3, 5, 7)))
		image = cv2.GaussianBlur(image, (size, size), 0)
	if rng.random() < 0.3:
		image = cv2.blur(image, (int(rng.integers(3, 12)), 1))  # robot turning
	return image


def batches(items, rng=None):
	"""Yield (input, target); with rng the order and the pictures are varied."""
	order = np.arange(len(items)) if rng is None else rng.permutation(len(items))
	for start in range(0, len(items), BATCH):
		blobs, targets = [], []
		for index in order[start : start + BATCH]:
			path, flags, _ = items[index]
			image = cv2.imread(path)
			if rng is not None:
				if rng.random() < 0.5:
					image, flags = mirror(image, flags)
				image = augment(image, rng)
			blobs.append(preprocess(image)[0])
			targets.append(flags)
		yield (
			torch.from_numpy(np.stack(blobs)),
			torch.tensor(targets, dtype=torch.float32),
		)


def fit(net, optimizer, epochs, train, tune, loss, rng, best):
	for epoch in range(epochs):
		net.train()
		for inputs, targets in batches(train, rng):
			optimizer.zero_grad()
			loss(net(inputs), targets).backward()
			optimizer.step()
		net.eval()
		with torch.no_grad():
			value = sum(
				loss(net(inputs), targets).item() * len(inputs)
				for inputs, targets in batches(tune)
			) / len(tune)
		print(f"epoch {epoch + 1}/{epochs}: tuning loss {value:.3f}", flush=True)
		if value < best[0]:
			best = (value, copy.deepcopy(net.state_dict()))
	return best


def main():
	root = sys.argv[1] if len(sys.argv) > 1 else "data"
	torch.manual_seed(0)
	rng = np.random.default_rng(0)
	everything = examples(root)
	train = [e for e in everything if e[2] == "train"]
	tune = [e for e in everything if e[2] == "val"]
	print(f"{len(train)} training frames, {len(tune)} tuning frames")

	flags = np.array([e[1] for e in train], dtype=np.float32)
	# A rare block weighs as much as the many frames without it.
	weight = torch.from_numpy((len(flags) - flags.sum(0)) / flags.sum(0))
	loss = nn.BCEWithLogitsLoss(pos_weight=weight)

	net = build()
	features, head = net[0], net[1]
	features.requires_grad_(False)
	optimizer = torch.optim.AdamW(head.parameters(), lr=1e-3, weight_decay=0.01)
	best = fit(net, optimizer, 10, train, tune, loss, rng, (float("inf"), None))
	features.requires_grad_(True)
	optimizer = torch.optim.AdamW(
		[
			{"params": features.parameters(), "lr": 5e-5},
			{"params": head.parameters(), "lr": 3e-4},
		],
		weight_decay=0.01,
	)
	best = fit(net, optimizer, 40, train, tune, loss, rng, best)
	net.load_state_dict(best[1])

	os.makedirs(os.path.dirname(MODEL), exist_ok=True)
	export(net, MODEL)
	probabilities = predict(MODEL, [e[0] for e in tune])
	truth = [e[1] for e in tune]
	thresholds = {
		key: choose_threshold(probabilities[:, i], [t[i] for t in truth])
		for i, key in enumerate(Detection._fields)
	}
	with open(THRESHOLDS, "w", newline="\n") as file:
		json.dump(thresholds, file, indent="\t")
		file.write("\n")
	limits = np.array([thresholds[key] for key in Detection._fields])
	print(f"best tuning loss {best[0]:.3f}, thresholds {thresholds}")
	report("tuning part", count(truth, probabilities >= limits))


if __name__ == "__main__":
	main()
