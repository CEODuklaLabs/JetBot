"""How often the network and the old detector miss a block or block needlessly.

python -m tools.evaluate [data] [--all] [--sheet wrong.jpg]
Without --all only the test part of the checked frames is used.
"""

import argparse
import json

import cv2
import numpy as np

from jetbot_web.detector import Detection, LineDetector
from jetbot_web.netdetector import NetDetector, preprocess
from tools.dataset import examples

MODEL = "models/blocker.onnx"
THRESHOLDS = "models/blocker.json"


def count(truth, predicted):
	"""Return {direction: (missed, should block, false, should not block)}."""
	result = {}
	for index, direction in enumerate(Detection._fields):
		pairs = [(t[index], p[index]) for t, p in zip(truth, predicted)]
		should = sum(t for t, _ in pairs)
		result[direction] = (
			sum(t and not p for t, p in pairs),
			should,
			sum(p and not t for t, p in pairs),
			len(pairs) - should,
		)
	return result


def choose_threshold(probabilities, truth, miss_cost=3):
	"""Pick the cheapest threshold; of equally cheap ones the closest to 0.5."""

	def cost(threshold):
		pairs = list(zip(probabilities, truth))
		missed = sum(t and p < threshold for p, t in pairs)
		false = sum(not t and p >= threshold for p, t in pairs)
		return miss_cost * missed + false

	candidates = [step / 100 for step in range(5, 96)]
	return min(candidates, key=lambda value: (cost(value), abs(value - 0.5)))


def predict(model, paths):
	"""Probabilities (N, 3), computed the same way as on the robot."""
	net = cv2.dnn.readNetFromONNX(model)
	result = []
	for path in paths:
		net.setInput(preprocess(cv2.imread(path)))
		result.append(1 / (1 + np.exp(-net.forward()[0])))
	return np.array(result)


def report(title, result):
	print(title)
	for direction, (missed, should, false, shouldnt) in result.items():
		print(
			f"  {direction:8} missed {missed:3}/{should:<4}"
			f"({100 * missed / max(should, 1):4.1f} %)  false {false:3}/{shouldnt:<4}"
			f"({100 * false / max(shouldnt, 1):4.1f} %)"
		)


def letters(flags):
	return "".join(c if f else "-" for c, f in zip("FLR", flags))


def sheet(path, wrong, limit=18):
	tiles = []
	for name, truth, predicted in wrong[:: max(1, len(wrong) // limit)][:limit]:
		image = cv2.imread(name)
		cv2.line(image, (0, 198), (640, 198), (0, 255, 255), 2)
		cv2.rectangle(image, (0, 0), (640, 34), (0, 0, 0), -1)
		text = f"{name[-17:-4]} truth {letters(truth)} net {letters(predicted)}"
		cv2.putText(image, text, (6, 25), 0, 0.8, (255, 255, 255), 2)
		tiles.append(cv2.resize(image, (426, 240)))
	while len(tiles) % 3:
		tiles.append(np.zeros((240, 426, 3), np.uint8))
	if tiles:
		rows = [np.hstack(tiles[i : i + 3]) for i in range(0, len(tiles), 3)]
		cv2.imwrite(path, np.vstack(rows))


def main():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("data", nargs="?", default="data")
	parser.add_argument("--all", action="store_true", help="not only the test part")
	parser.add_argument("--sheet", help="picture of the frames the network got wrong")
	args = parser.parse_args()
	chosen = [e for e in examples(args.data) if args.all or e[2] == "test"]
	paths = [path for path, _, _ in chosen]
	truth = [flags for _, flags, _ in chosen]
	with open(THRESHOLDS) as file:
		thresholds = json.load(file)
	# The robot's own class, so its darkness and other checks are measured too.
	robot = NetDetector(MODEL, THRESHOLDS)
	network = [robot.detect(cv2.imread(path)) for path in paths]
	detector = LineDetector()
	old = [detector.detect(cv2.imread(path)) for path in paths]
	print(f"{len(chosen)} frames, thresholds {thresholds}")
	report("network", count(truth, network))
	report("old OpenCV detector", count(truth, old))
	if args.sheet:
		wrong = [(p, t, n) for p, t, n in zip(paths, truth, network) if t != n]
		print(f"network wrong on {len(wrong)} frames")
		sheet(args.sheet, wrong)


if __name__ == "__main__":
	main()
