import itertools
import os
import shutil
import tempfile
import unittest

import numpy as np

from tools.dataset import examples, mirror, split, training_flags
from tools.labels import write_labels
from tools.test_labels import make_session


class ExamplesTest(unittest.TestCase):
	def test_only_checked_frames_with_the_training_rule(self):
		root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, root, True)
		session = make_session(root, "session-a")
		write_labels(os.path.join(session, "checked.csv"), {"000002.jpg": (1, 1, 1)})
		self.assertEqual(
			examples(root),
			[(os.path.join(session, "000002.jpg"), (True, False, False), "train")],
		)


class TrainingFlagsTest(unittest.TestCase):
	def test_line_across_everything_blocks_only_forward(self):
		self.assertEqual(training_flags((True, True, True)), (True, False, False))

	def test_other_combinations_stay(self):
		for flags in itertools.product((False, True), repeat=3):
			if not all(flags):
				self.assertEqual(training_flags(flags), flags)


class SplitTest(unittest.TestCase):
	def setUp(self):
		self.names = [f"{number:06d}.jpg" for number in range(500)]
		self.parts = split(self.names)
		self.order = [self.parts[name] for name in self.names]

	def test_fourth_block_of_five_tunes_and_fifth_tests(self):
		self.assertEqual(set(self.order[150:200]), {"val"})
		self.assertEqual(set(self.order[200:250]), {"test"})
		self.assertEqual(set(self.order[400:450]), {"val"})
		self.assertEqual(self.order.count("val"), 100)
		self.assertEqual(self.order.count("test"), 100)

	def test_training_keeps_a_gap_from_the_other_parts(self):
		# Neighbouring frames are nearly the same picture.
		self.assertEqual(self.order[144:150], ["train"] + [None] * 5)
		self.assertEqual(self.order[250:256], [None] * 5 + ["train"])
		self.assertEqual(self.order[:145], ["train"] * 145)

	def test_every_name_gets_a_part(self):
		self.assertEqual(sorted(self.parts), self.names)


class MirrorTest(unittest.TestCase):
	def test_swaps_picture_and_sides(self):
		image = np.zeros((2, 4, 3), np.uint8)
		image[:, 0] = 200
		mirrored, flags = mirror(image, (True, True, False))
		self.assertEqual(flags, (True, False, True))
		self.assertEqual(mirrored[0, 3, 0], 200)
		self.assertEqual(mirrored[0, 0, 0], 0)


if __name__ == "__main__":
	unittest.main()
