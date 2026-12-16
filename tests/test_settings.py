import unittest

from jetbot_web.camera import PIPELINE, camera_pipeline
from jetbot_web.motors import i2c_settings


class SettingsTest(unittest.TestCase):
	def test_i2c_defaults_are_the_jetbot_board(self):
		self.assertEqual(i2c_settings({}), (1, 0x60))

	def test_i2c_from_environment(self):
		environ = {"JETBOT_I2C_BUS": "7", "JETBOT_I2C_ADDRESS": "0x40"}
		self.assertEqual(i2c_settings(environ), (7, 0x40))

	def test_empty_value_means_default(self):
		environ = {"JETBOT_I2C_BUS": "", "JETBOT_I2C_ADDRESS": ""}
		self.assertEqual(i2c_settings(environ), (1, 0x60))

	def test_camera_default(self):
		self.assertEqual(camera_pipeline({}), PIPELINE)

	def test_camera_from_environment(self):
		pipeline = "v4l2src ! videoconvert ! appsink"
		self.assertEqual(camera_pipeline({"JETBOT_CAMERA": pipeline}), pipeline)


if __name__ == "__main__":
	unittest.main()
