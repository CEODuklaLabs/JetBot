import unittest

import cv2
import numpy as np

from jetbot_web.detector import Detection, LineDetector


def floor(value=220):
	return np.full((360, 640, 3), value, np.uint8)


def vertical_line(frame, x, width=30):
	frame[:, x : x + width] = 20
	return frame


def horizontal_line(frame, y, height=30):
	frame[y : y + height, :] = 20
	return frame


class LineDetectorTest(unittest.TestCase):
	def detect(self, frame):
		return LineDetector().detect(frame)

	def test_clear_floor(self):
		self.assertEqual(self.detect(floor()), Detection(False, False, False))

	def test_line_in_center(self):
		frame = vertical_line(floor(), 305)
		self.assertEqual(self.detect(frame), Detection(True, False, False))

	def test_line_across_whole_view(self):
		frame = horizontal_line(floor(), 250)
		self.assertEqual(self.detect(frame), Detection(True, False, False))

	def test_line_only_left(self):
		frame = vertical_line(floor(), 80)
		self.assertEqual(self.detect(frame), Detection(False, True, False))

	def test_line_only_right(self):
		frame = vertical_line(floor(), 530)
		self.assertEqual(self.detect(frame), Detection(False, False, True))

	def test_separate_lines(self):
		frame = vertical_line(vertical_line(floor(), 305), 80)
		self.assertEqual(self.detect(frame), Detection(True, True, False))

	def test_thin_line_on_zone_border_is_not_lost(self):
		frame = vertical_line(floor(), 207, width=12)
		self.assertEqual(self.detect(frame), Detection(True, False, False))

	def test_line_above_roi_ignored(self):
		frame = horizontal_line(floor(), 50)
		self.assertEqual(self.detect(frame), Detection(False, False, False))

	def test_soft_shadow_ignored(self):
		ramp = np.linspace(220, 50, 640).astype(np.uint8)
		frame = np.dstack([np.tile(ramp, (360, 1))] * 3)
		self.assertEqual(self.detect(frame), Detection(False, False, False))

	def test_dark_frame_blocks(self):
		self.assertEqual(self.detect(floor(10)), Detection(True, True, True))

	def test_greyish_line_on_darker_floor(self):
		# Levels measured on the robot: tape with glare is far from black.
		frame = floor(125)
		frame[:, 305:335] = 80
		self.assertEqual(self.detect(frame), Detection(True, False, False))

	def test_blurred_line_is_not_taken_for_shadow(self):
		frame = floor(120)
		frame[:, 295:345] = 40
		frame = cv2.blur(frame, (5, 1))
		self.assertEqual(self.detect(frame), Detection(True, False, False))

	def test_wide_line_is_not_taken_for_floor(self):
		frame = floor(130)
		frame[:, 120:520] = 40
		self.assertEqual(self.detect(frame), Detection(True, False, False))


if __name__ == "__main__":
	unittest.main()
