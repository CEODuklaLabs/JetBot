import os
import shutil
import tempfile
import unittest

import cv2
import numpy as np

from tools.labels import Dataset, annotate, read_labels, write_labels

HEADER = "file,forward,left,right"


def make_session(root, name, line_at=()):
	"""Create a session folder; frames whose index is in line_at get a line ahead."""
	session = os.path.join(root, name)
	os.makedirs(session)
	for index in range(2):
		frame = np.full((360, 640, 3), 220, np.uint8)
		if index in line_at:
			frame[:, 305:335] = 20
		cv2.imwrite(os.path.join(session, f"{index + 1:06d}.jpg"), frame)
	return session


def lines(path):
	with open(path) as file:
		return file.read().splitlines()


class LabelsTest(unittest.TestCase):
	def setUp(self):
		self.root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.root, True)

	def test_write_and_read(self):
		path = os.path.join(self.root, "x.csv")
		write_labels(
			path, {"b.jpg": (False, True, False), "a.jpg": (True, False, False)}
		)
		self.assertEqual(lines(path), [HEADER, "a.jpg,1,0,0", "b.jpg,0,1,0"])
		self.assertEqual(read_labels(path)["b.jpg"], (False, True, False))

	def test_missing_file_has_no_labels(self):
		self.assertEqual(read_labels(os.path.join(self.root, "none.csv")), {})

	def test_annotate_writes_auto_and_keeps_robot_labels(self):
		session = make_session(self.root, "session-a", line_at=(1,))
		original = os.path.join(session, "labels.csv")
		write_labels(original, {"000001.jpg": (True, True, True)})
		self.assertEqual(annotate(session), 2)
		self.assertEqual(
			lines(os.path.join(session, "auto.csv")),
			[HEADER, "000001.jpg,0,0,0", "000002.jpg,1,0,0"],
		)
		self.assertEqual(lines(original), [HEADER, "000001.jpg,1,1,1"])

	def test_dataset_offers_auto_until_checked(self):
		session = make_session(self.root, "session-a", line_at=(1,))
		annotate(session)
		dataset = Dataset(self.root)
		self.assertEqual(
			dataset.items()[1],
			{
				"session": "session-a",
				"file": "000002.jpg",
				"forward": True,
				"left": False,
				"right": False,
				"checked": False,
			},
		)
		dataset.save("session-a", "000002.jpg", (False, False, True))
		item = Dataset(self.root).items()[1]
		self.assertEqual((item["right"], item["checked"]), (True, True))
		self.assertEqual(
			lines(os.path.join(session, "checked.csv")), [HEADER, "000002.jpg,0,0,1"]
		)

	def test_dataset_rejects_unknown_frame(self):
		make_session(self.root, "session-a")
		dataset = Dataset(self.root)
		for session, name in (("session-a", "../x.jpg"), ("..", "000001.jpg")):
			with self.assertRaises(KeyError):
				dataset.save(session, name, (False, False, False))
			with self.assertRaises(KeyError):
				dataset.path(session, name)


if __name__ == "__main__":
	unittest.main()
