import unittest

import numpy as np

from jetbot_web.netdetector import preprocess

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


if __name__ == "__main__":
	unittest.main()
