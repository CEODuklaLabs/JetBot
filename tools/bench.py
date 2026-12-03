"""Run an exported network with OpenCV on real frames: time and outputs.

python3 -m tools.bench model.onnx frames_dir [outputs.npy]
Runs on the PC and on the robot (Python 3.6).
"""

import glob
import os
import sys
import time

import cv2
import numpy as np

from jetbot_web.netdetector import preprocess


def main():
	model, folder = sys.argv[1], sys.argv[2]
	net = cv2.dnn.readNetFromONNX(model)
	paths = sorted(glob.glob(os.path.join(folder, "*.jpg")))[:50]
	frames = [cv2.imread(path) for path in paths]
	outputs, times = [], []
	for number, frame in enumerate([frames[0]] + frames):
		start = time.monotonic()
		net.setInput(preprocess(frame))
		output = net.forward()
		if number:  # the first run only warms up
			times.append(time.monotonic() - start)
			outputs.append(output[0].copy())
	print(
		"OpenCV {}, {} frames, median {:.0f} ms, slowest {:.0f} ms".format(
			cv2.__version__, len(times), np.median(times) * 1000, max(times) * 1000
		)
	)
	if len(sys.argv) > 3:
		np.save(sys.argv[3], np.array(outputs))


if __name__ == "__main__":
	main()
