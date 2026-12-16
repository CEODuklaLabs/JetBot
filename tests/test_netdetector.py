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


def floor(darkest=90, lightest=150):
	"""A frame with some variation in it, like a real floor."""
	shades = np.linspace(darkest, lightest, 640).astype(np.uint8)
	return np.dstack([np.tile(shades, (360, 1))] * 3)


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

	def answering(self, logits, thresholds=(0.5, 0.5, 0.5)):
		"""A detector whose network always answers with these numbers."""

		class FixedNet:
			def setInput(self, blob):
				pass

			def forward(self):
				return np.array([logits], np.float32)

		detector = self.detector(*thresholds)
		detector._net = FixedNet()
		return detector

	def test_each_direction_has_its_own_threshold(self):
		# Logit 0 is probability 0.5.
		detector = self.answering((0, 0, 0), (0.4, 0.6, 0.4))
		self.assertEqual(detector.detect(floor()), Detection(True, False, True))

	def test_darkness_blocks_everything(self):
		detector = self.answering((-9, -9, -9))
		self.assertEqual(detector.detect(floor(0, 60)), Detection(True, True, True))

	def test_picture_without_any_texture_blocks_everything(self):
		# A covered lens or something right in front of it, however bright.
		detector = self.answering((-9, -9, -9))
		for value in (60, 120, 234):
			self.assertEqual(detector.detect(frame(value)), Detection(True, True, True))
		self.assertEqual(detector.detect(floor()), Detection(False, False, False))

	def test_broken_numbers_block_everything(self):
		detector = self.answering((np.nan, np.nan, np.nan))
		self.assertEqual(detector.detect(floor()), Detection(True, True, True))

	def test_threshold_that_is_not_a_probability_fails_at_start(self):
		for value in ("NaN", "47", "0", "1", "-0.5", '"0.47"', "null", "true"):
			text = f'{{"forward": {value}, "left": 0.5, "right": 0.5}}'
			with self.assertRaises(ValueError, msg=value):
				NetDetector(MODEL, self.write("t.json", text))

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
