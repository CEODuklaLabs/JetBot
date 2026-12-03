import json
import os
import shutil
import tempfile
import unittest

import cv2
import numpy as np

from jetbot_web.__main__ import make_detector
from jetbot_web.detector import Detection, LineDetector
from jetbot_web.netdetector import NetDetector, preprocess

MODELS = os.path.join(os.path.dirname(__file__), "..", "models")
MODEL = os.path.join(MODELS, "blocker.onnx")
THRESHOLDS = os.path.join(MODELS, "blocker.json")

MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


def frame(value=120):
	return np.full((360, 640, 3), value, np.uint8)


class PreprocessTest(unittest.TestCase):
	def test_shape_and_type(self):
		blob = preprocess(frame())
		self.assertEqual(blob.shape, (1, 3, 96, 224))
		self.assertEqual(blob.dtype, np.float32)

	def test_channels_are_rgb_and_normalised(self):
		image = frame(0)
		image[198:] = (0, 0, 255)  # red in BGR order
		blob = preprocess(image)
		for channel, value in enumerate((1.0, 0.0, 0.0)):
			expected = (value - MEAN[channel]) / STD[channel]
			np.testing.assert_allclose(blob[0, channel], expected, rtol=1e-5)

	def test_ignores_everything_above_the_guarded_area(self):
		changed = frame()
		changed[:198] = 0
		np.testing.assert_array_equal(preprocess(frame()), preprocess(changed))

	def test_left_stays_left(self):
		image = frame()
		image[198:, :320] = 20
		blob = preprocess(image)
		self.assertTrue((blob[0, :, :, :100] < blob[0, :, :, 124:]).all())


class NetDetectorTest(unittest.TestCase):
	def setUp(self):
		self.folder = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.folder, True)

	def write(self, name, text):
		path = os.path.join(self.folder, name)
		with open(path, "w") as file:
			file.write(text)
		return path

	def detector(self, forward, left, right):
		values = {"forward": forward, "left": left, "right": right}
		return NetDetector(MODEL, self.write("t.json", json.dumps(values)))

	def test_each_direction_has_its_own_threshold(self):
		# Probabilities lie between 0 and 1, so 0 always blocks and 2 never does.
		self.assertEqual(
			self.detector(0, 2, 0).detect(frame()), Detection(True, False, True)
		)
		self.assertEqual(
			self.detector(2, 0, 2).detect(frame()), Detection(False, True, False)
		)

	def test_darkness_blocks_everything(self):
		self.assertEqual(
			self.detector(2, 2, 2).detect(frame(10)), Detection(True, True, True)
		)

	def test_broken_numbers_block_everything(self):
		class BrokenNet:
			def setInput(self, blob):
				pass

			def forward(self):
				return np.full((1, 3), np.nan, np.float32)

		detector = self.detector(0.5, 0.5, 0.5)
		detector._net = BrokenNet()
		self.assertEqual(detector.detect(frame()), Detection(True, True, True))

	def test_missing_or_broken_files_fail_at_start(self):
		missing = os.path.join(self.folder, "nothing")
		broken = self.write("broken.onnx", "not a network")
		for model in (missing, broken):
			with self.assertRaises((OSError, cv2.error)):
				NetDetector(model, THRESHOLDS)
		with self.assertRaises(OSError):
			NetDetector(MODEL, missing)
		with self.assertRaises(KeyError):
			NetDetector(MODEL, self.write("t.json", '{"forward": 0.5}'))

	def test_robot_uses_the_network_unless_told_otherwise(self):
		self.assertIsInstance(make_detector([]), NetDetector)
		self.assertIsInstance(make_detector(["--opencv"]), LineDetector)


if __name__ == "__main__":
	unittest.main()
