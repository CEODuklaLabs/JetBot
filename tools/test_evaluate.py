import unittest

from tools.evaluate import choose_threshold, count

F, T = False, True


class CountTest(unittest.TestCase):
	def test_counts_missed_and_false_blocks_per_direction(self):
		truth = [(T, F, F), (T, T, F), (F, F, F)]
		predicted = [(F, F, F), (T, T, T), (F, F, F)]
		# (missed, should block, false, should not block)
		self.assertEqual(
			count(truth, predicted),
			{"forward": (1, 2, 0, 1), "left": (0, 1, 0, 2), "right": (0, 0, 1, 3)},
		)


class ThresholdTest(unittest.TestCase):
	def test_clear_separation_takes_the_middle(self):
		self.assertEqual(choose_threshold([0.1, 0.2, 0.8, 0.9], [F, F, T, T]), 0.5)

	def test_missing_a_block_costs_more_than_a_false_one(self):
		# Up to 0.3 one frame is blocked needlessly; above it a block is missed (x3).
		self.assertEqual(choose_threshold([0.3, 0.7], [T, F]), 0.3)


if __name__ == "__main__":
	unittest.main()
