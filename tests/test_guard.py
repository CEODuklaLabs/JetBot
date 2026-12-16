import unittest

from jetbot_web.detector import Detection
from jetbot_web.guard import Guard

CLEAR = Detection(False, False, False)
AHEAD = Detection(True, False, False)


class FakeMotors:
	def __init__(self):
		self.speeds = (0, 0)
		self.fail = False

	def set(self, left, right):
		self.speeds = (left, right)
		if self.fail:
			raise OSError("i2c")

	def stop(self):
		self.speeds = (0, 0)


class Clock:
	def __init__(self):
		self.now = 100.0

	def __call__(self):
		return self.now


class GuardTest(unittest.TestCase):
	def setUp(self):
		self.motors = FakeMotors()
		self.clock = Clock()
		self.guard = Guard(self.motors, clock=self.clock)

	def see(self, detection=CLEAR):
		self.guard.update(detection, self.clock.now)

	def drive(self, direction="forward", client="a", speed=1.0):
		return self.guard.drive(client, direction, speed)

	def test_blocked_without_frame(self):
		self.assertEqual(self.drive("forward"), "blocked")
		self.assertEqual(self.drive("backward"), "ok")

	def test_drive_when_clear(self):
		self.see()
		self.assertEqual(self.drive(), "ok")
		self.assertEqual(self.motors.speeds, (0.5, 0.5))
		self.assertEqual(self.guard.status("a")["moving"], "forward")

	def test_turns_in_place(self):
		self.see()
		self.drive("left")
		self.assertEqual(self.motors.speeds, (-0.5, 0.5))
		self.drive("right")
		self.assertEqual(self.motors.speeds, (0.5, -0.5))

	def test_block_while_moving_stops(self):
		self.see()
		self.drive()
		self.see(AHEAD)
		self.assertEqual(self.motors.speeds, (0, 0))
		self.assertIsNone(self.guard.status("a")["moving"])

	def test_command_timeout_stops(self):
		self.see()
		self.drive()
		self.clock.now += 0.51
		self.see()
		self.guard.tick()
		self.assertEqual(self.motors.speeds, (0, 0))

	def test_stale_frame_stops_and_blocks(self):
		self.see()
		self.clock.now += 0.4
		self.drive()
		self.clock.now += 0.11
		self.guard.tick()
		self.assertEqual(self.motors.speeds, (0, 0))
		self.assertEqual(self.drive("left"), "blocked")
		self.assertFalse(self.guard.status("a")["camera_ok"])

	def test_backward_survives_stale_frame(self):
		self.see()
		self.clock.now += 5
		self.assertEqual(self.drive("backward"), "ok")
		self.guard.tick()
		self.assertEqual(self.motors.speeds, (-0.5, -0.5))

	def test_unblock_needs_three_clear_frames(self):
		self.see(AHEAD)
		self.see()
		self.see()
		self.assertEqual(self.drive(), "blocked")
		self.see()
		self.assertEqual(self.drive(), "ok")

	def test_second_client_busy(self):
		self.see()
		self.drive(client="a")
		self.assertEqual(self.drive(client="b"), "busy")
		self.assertTrue(self.guard.status("b")["busy"])
		self.assertFalse(self.guard.status("a")["busy"])
		self.clock.now += 2.01
		self.see()
		self.assertEqual(self.drive(client="b"), "ok")

	def test_invalid_input_raises(self):
		self.see()
		bad = [
			("up", 1.0),
			("forward", float("nan")),
			("forward", -1),
			("forward", "fast"),
			("forward", True),
			(["forward"], 1.0),
		]
		for direction, speed in bad:
			with self.assertRaises(ValueError):
				self.guard.drive("a", direction, speed)
		self.assertEqual(self.motors.speeds, (0, 0))

	def test_motor_error_stops(self):
		self.see()
		self.motors.fail = True
		with self.assertRaises(OSError):
			self.drive()
		self.assertEqual(self.motors.speeds, (0, 0))


if __name__ == "__main__":
	unittest.main()
