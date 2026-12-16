import os
import shutil
import tempfile
import unittest

import numpy as np

from jetbot_web.detector import Detection
from jetbot_web.recorder import Recorder

FRAME = np.zeros((360, 640, 3), np.uint8)
AHEAD = Detection(True, False, False)


class RecorderTest(unittest.TestCase):
	def setUp(self):
		self.directory = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.directory, True)
		self.recorder = Recorder(self.directory, min_free=0)

	def sessions(self):
		return sorted(os.listdir(self.directory))

	def read(self, session, name):
		with open(os.path.join(self.directory, session, name)) as file:
			return file.read().splitlines()

	def test_nothing_saved_until_started(self):
		self.recorder.offer(FRAME, AHEAD, 10.0)
		self.assertEqual(self.sessions(), [])
		self.assertEqual(self.recorder.status(), {"recording": False, "saved": 0})

	def test_saves_frame_and_label_at_interval(self):
		self.recorder.start()
		for captured_at in (10.0, 10.2, 10.49, 10.5, 11.0):
			self.recorder.offer(FRAME, AHEAD, captured_at)
		session = self.sessions()[0]
		self.assertEqual(
			self.read(session, "labels.csv"),
			[
				"file,forward,left,right",
				"000001.jpg,1,0,0",
				"000002.jpg,1,0,0",
				"000003.jpg,1,0,0",
			],
		)
		self.assertTrue(
			os.path.getsize(os.path.join(self.directory, session, "000003.jpg"))
		)
		self.assertEqual(self.recorder.status(), {"recording": True, "saved": 3})

	def test_stop_and_new_session_keeps_old_one(self):
		self.recorder.start()
		self.recorder.offer(FRAME, AHEAD, 10.0)
		self.recorder.stop()
		self.recorder.offer(FRAME, AHEAD, 20.0)
		self.recorder.start()
		self.assertEqual(len(self.sessions()), 2)
		self.assertEqual(len(self.read(self.sessions()[0], "labels.csv")), 2)

	def test_start_twice_keeps_one_session(self):
		self.recorder.start()
		self.recorder.start()
		self.assertEqual(len(self.sessions()), 1)

	def test_full_disk_stops_recording(self):
		recorder = Recorder(self.directory, min_free=10**18)
		recorder.start()
		recorder.offer(FRAME, AHEAD, 10.0)
		self.assertEqual(recorder.status(), {"recording": False, "saved": 0})

	def test_write_error_does_not_raise(self):
		self.recorder.start()
		shutil.rmtree(self.directory)
		with self.assertLogs("jetbot_web.recorder"):
			self.recorder.offer(FRAME, AHEAD, 10.0)
		self.assertFalse(self.recorder.status()["recording"])


if __name__ == "__main__":
	unittest.main()
