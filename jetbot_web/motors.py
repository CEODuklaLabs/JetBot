"""Two DC motors of the JetBot, driven by a PCA9685 over I2C."""

import argparse
import os
import time

I2C_SLAVE = 0x0703
ALL_OFF_HIGH = 0xFD
FULL = 0x10

# PCA9685 channels of one wheel. Both known board wirings are driven at once.
LEFT = {"pwm": 8, "forward": 10, "backward": 9, "alt_forward": 1, "alt_backward": 0}
RIGHT = {"pwm": 13, "forward": 11, "backward": 12, "alt_forward": 2, "alt_backward": 3}


class I2CBus:
	def __init__(self, bus=1, address=0x60):
		import fcntl

		self._fd = os.open("/dev/i2c-{}".format(bus), os.O_RDWR)
		fcntl.ioctl(self._fd, I2C_SLAVE, address)

	def write(self, register, value):
		os.write(self._fd, bytes([register, value]))


class Motors:
	def __init__(self, bus):
		self._bus = bus
		self.stop()
		bus.write(0x00, 0x10)  # sleep, so the prescaler can be changed
		bus.write(0xFE, 3)
		bus.write(0x00, 0x00)
		time.sleep(0.005)
		bus.write(0x00, 0xA1)
		bus.write(0x01, 0x04)

	def set(self, left, right):
		"""Set wheel speeds, each from -1 (full backward) to 1 (full forward)."""
		self._wheel(LEFT, left)
		self._wheel(RIGHT, right)

	def stop(self):
		self._bus.write(ALL_OFF_HIGH, FULL)

	def _wheel(self, channels, speed):
		speed = max(-1.0, min(1.0, speed))
		duty = int(abs(speed) * 4095)
		self._level(channels["forward"], speed > 0)
		self._level(channels["backward"], speed < 0)
		self._duty(channels["pwm"], duty)
		self._duty(channels["alt_forward"], duty if speed > 0 else 0)
		self._duty(channels["alt_backward"], duty if speed < 0 else 0)

	def _level(self, channel, high):
		if high:
			self._channel(channel, FULL, 0, 0)
		else:
			self._channel(channel, 0, 0, FULL)

	def _duty(self, channel, duty):
		if duty:
			self._channel(channel, 0, duty & 0xFF, duty >> 8)
		else:
			self._channel(channel, 0, 0, FULL)

	def _channel(self, channel, on_high, off_low, off_high):
		base = 0x06 + 4 * channel
		for offset, value in enumerate((0, on_high, off_low, off_high)):
			self._bus.write(base + offset, value)


def main():
	parser = argparse.ArgumentParser(description="JetBot motors")
	parser.add_argument("--off", action="store_true", help="stop both motors")
	if parser.parse_args().off:
		Motors(I2CBus()).stop()


if __name__ == "__main__":
	main()
