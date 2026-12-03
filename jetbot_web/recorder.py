"""Save camera frames with the detector's guess, as training data for the network."""

import logging
import os
import shutil
import threading
import time

import cv2

log = logging.getLogger(__name__)


class Recorder:
	def __init__(self, directory, interval=0.5, min_free=10**9):
		self._directory = directory
		self._interval = interval
		self._min_free = min_free
		self._lock = threading.Lock()
		self._session = None
		self._saved = 0
		self._saved_at = None

	def start(self):
		with self._lock:
			if self._session:
				return
			name = time.strftime("session-%Y%m%d-%H%M%S")
			path = os.path.join(self._directory, name)
			number = 1
			# The robot clock can be wrong; never write into an older session.
			while os.path.exists(path):
				number += 1
				path = os.path.join(self._directory, f"{name}-{number}")
			os.makedirs(path)
			with open(os.path.join(path, "labels.csv"), "w") as labels:
				labels.write("file,forward,left,right\n")
			self._session = path
			self._saved = 0
			self._saved_at = None

	def stop(self):
		with self._lock:
			self._session = None

	def offer(self, frame, detection, captured_at):
		"""Save the frame if recording and the interval passed. Never raises."""
		with self._lock:
			if not self._session:
				return
			if (
				self._saved_at is not None
				and captured_at - self._saved_at < self._interval
			):
				return
			try:
				self._save(frame, detection)
				self._saved_at = captured_at
			except OSError:
				log.exception("recording stopped")
				self._session = None

	def status(self):
		with self._lock:
			return {"recording": self._session is not None, "saved": self._saved}

	def _save(self, frame, detection):
		if shutil.disk_usage(self._session).free < self._min_free:
			raise OSError("not enough free space")
		name = f"{self._saved + 1:06d}.jpg"
		path = os.path.join(self._session, name)
		if not cv2.imwrite(path, frame, [cv2.IMWRITE_JPEG_QUALITY, 95]):
			raise OSError("could not write " + path)
		flags = ",".join(str(int(flag)) for flag in detection)
		with open(os.path.join(self._session, "labels.csv"), "a") as labels:
			labels.write(f"{name},{flags}\n")
		self._saved += 1
