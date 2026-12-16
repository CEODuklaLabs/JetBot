import unittest

from jetbot_web.motors import Motors


class FakeBus:
	def __init__(self):
		self.registers = {}
		self.writes = []

	def write(self, register, value):
		self.registers[register] = value
		self.writes.append((register, value))

	def channel(self, number):
		"""Return "on", "off" or the duty value of one PWM channel."""
		base = 0x06 + 4 * number
		on_high = self.registers[base + 1]
		off_low = self.registers[base + 2]
		off_high = self.registers[base + 3]
		if on_high & 0x10:
			return "on"
		if off_high & 0x10:
			return "off"
		return off_low | off_high << 8


class MotorsTest(unittest.TestCase):
	def setUp(self):
		self.bus = FakeBus()
		self.motors = Motors(self.bus)

	def channels(self, *numbers):
		return [self.bus.channel(number) for number in numbers]

	def test_init_leaves_motors_off(self):
		self.assertEqual(self.bus.registers[0xFD], 0x10)
		self.assertEqual(self.bus.registers[0xFE], 3)

	# The motors are wired reversed: robot-forward uses the "backward" pins.
	def test_forward_left_wheel(self):
		self.motors.set(0.5, 0)
		self.assertEqual(
			self.channels(9, 10, 8, 0, 1), ["on", "off", 2047, 2047, "off"]
		)
		self.assertEqual(self.channels(11, 12, 13, 2, 3), ["off"] * 5)

	def test_backward_right_wheel(self):
		self.motors.set(0, -0.5)
		self.assertEqual(
			self.channels(11, 12, 13, 2, 3), ["on", "off", 2047, 2047, "off"]
		)
		self.assertEqual(self.channels(8, 9, 10, 0, 1), ["off"] * 5)

	def test_values_are_clamped(self):
		self.motors.set(5, -5)
		self.assertEqual(self.channels(8, 0, 13, 2), [4095] * 4)

	def test_stop(self):
		self.motors.set(1, 1)
		self.motors.stop()
		self.assertEqual(self.bus.writes[-1], (0xFD, 0x10))


if __name__ == "__main__":
	unittest.main()
