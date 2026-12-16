"""The only owner of the motors: joins web commands with what the camera sees."""

import math
import threading
import time

DIRECTIONS = {
	"forward": (1, 1),
	"backward": (-1, -1),
	"left": (-1, 1),
	"right": (1, -1),
}
GUARDED = ("forward", "left", "right")


class Guard:
	def __init__(
		self,
		motors,
		command_timeout=0.5,
		frame_timeout=0.5,
		lease=2.0,
		clear_frames=3,
		max_speed=0.5,
		clock=time.monotonic,
	):
		self._motors = motors
		self._command_timeout = command_timeout
		self._frame_timeout = frame_timeout
		self._lease = lease
		self._clear_frames = clear_frames
		self._max_speed = max_speed
		self._clock = clock
		self._lock = threading.Lock()
		# Clear frames still needed before each direction is free again.
		self._pending = dict.fromkeys(GUARDED, 0)
		self._frame_at = None
		self._moving = None
		self._owner = None
		self._command_at = 0.0

	def update(self, detection, captured_at):
		with self._lock:
			for direction in GUARDED:
				if getattr(detection, direction):
					self._pending[direction] = self._clear_frames
				elif self._pending[direction]:
					self._pending[direction] -= 1
			self._frame_at = captured_at
			if self._moving and self._blocked(self._moving):
				self._halt()

	def drive(self, client, direction, speed):
		if not isinstance(direction, str) or direction not in DIRECTIONS:
			raise ValueError("unknown direction")
		if (
			isinstance(speed, bool)
			or not isinstance(speed, (int, float))
			or not math.isfinite(speed)
			or not 0 < speed <= 1
		):
			raise ValueError("speed must be a number from 0 to 1")
		with self._lock:
			if self._busy(client):
				return "busy"
			self._owner = client
			self._command_at = self._clock()
			if self._blocked(direction):
				self._halt()
				return "blocked"
			left, right = DIRECTIONS[direction]
			power = min(speed, self._max_speed)
			self._moving = direction
			try:
				self._motors.set(left * power, right * power)
			except OSError:
				self._halt()
				raise
			return "ok"

	def stop(self):
		with self._lock:
			self._halt()

	def tick(self):
		"""Call often: stops the motors when commands or frames stop coming."""
		with self._lock:
			if not self._moving:
				return
			late = self._clock() - self._command_at > self._command_timeout
			if late or self._blocked(self._moving):
				self._halt()

	def status(self, client):
		with self._lock:
			return {
				"blocked": {name: self._blocked(name) for name in GUARDED},
				"moving": self._moving,
				"camera_ok": self._camera_ok(),
				"busy": self._busy(client),
			}

	def _halt(self):
		# _moving is cleared only after a successful stop, so tick() can retry.
		self._motors.stop()
		self._moving = None

	def _camera_ok(self):
		if self._frame_at is None:
			return False
		return self._clock() - self._frame_at <= self._frame_timeout

	def _blocked(self, direction):
		if direction not in GUARDED:
			return False
		return not self._camera_ok() or self._pending[direction] > 0

	def _busy(self, client):
		if self._owner is None or self._owner == client:
			return False
		return self._clock() - self._command_at < self._lease
