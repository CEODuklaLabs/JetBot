import queue
import unittest

import numpy as np

from jetbot_web.camera import Camera

FRAME = np.zeros((360, 640, 3), np.uint8)


class FakeSource:
	def __init__(self):
		self.results = queue.Queue()

	def read(self):
		try:
			return self.results.get(timeout=0.01)
		except queue.Empty:
			return False, None


class CameraTest(unittest.TestCase):
	def setUp(self):
		self.source = FakeSource()
		self.received = queue.Queue()
		self.fail_next = False
		self.camera = Camera(self.on_frame, source=self.source, clock=lambda: 7.0)
		self.camera.start()
		self.addCleanup(self.camera.stop)

	def on_frame(self, frame, captured_at):
		if self.fail_next:
			self.fail_next = False
			self.received.put("failed")
			raise RuntimeError("detector broke")
		self.received.put(captured_at)

	def test_frames_reach_callback(self):
		self.assertIsNone(self.camera.latest_jpeg())
		self.source.results.put((True, FRAME))
		self.assertEqual(self.received.get(timeout=2), 7.0)
		jpeg, number = self.camera.latest_jpeg()
		self.assertEqual(jpeg[:2], b"\xff\xd8")
		self.assertEqual(number, 1)

	def test_failed_read_calls_nothing(self):
		self.source.results.put((False, None))
		with self.assertRaises(queue.Empty):
			self.received.get(timeout=0.3)

	def test_callback_error_keeps_thread(self):
		self.fail_next = True
		with self.assertLogs("jetbot_web.camera"):
			self.source.results.put((True, FRAME))
			self.assertEqual(self.received.get(timeout=2), "failed")
			self.source.results.put((True, FRAME))
			self.assertEqual(self.received.get(timeout=2), 7.0)


if __name__ == "__main__":
	unittest.main()
