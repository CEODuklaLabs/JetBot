"""Read the CSI camera in its own thread."""

import logging
import os
import threading
import time

import cv2

PIPELINE = (
	"nvarguscamerasrc ! "
	"video/x-raw(memory:NVMM), width=1280, height=720, framerate=30/1, format=NV12 ! "
	"nvvidconv flip-method=0 ! video/x-raw, width=640, height=360, format=BGRx ! "
	"videoconvert ! video/x-raw, format=BGR ! appsink drop=1 max-buffers=1"
)

log = logging.getLogger(__name__)


def camera_pipeline(environ):
	"""Return the GStreamer pipeline; JETBOT_CAMERA replaces the CSI one."""
	return environ.get("JETBOT_CAMERA") or PIPELINE


class Camera:
	def __init__(self, on_frame, source=None, clock=time.monotonic):
		self._on_frame = on_frame
		self._source = source
		self._clock = clock
		self._latest = None
		self._stopping = threading.Event()
		self._thread = None

	def start(self):
		if self._source is None:
			self._source = cv2.VideoCapture(
				camera_pipeline(os.environ), cv2.CAP_GSTREAMER
			)
			if not self._source.isOpened():
				log.error("camera did not open, only backward will work")
		self._thread = threading.Thread(target=self._run, daemon=True)
		self._thread.start()

	def stop(self):
		self._stopping.set()
		if self._thread:
			self._thread.join(timeout=2)
		# Without a release the nvargus daemon can keep the camera busy.
		release = getattr(self._source, "release", None)
		if release and not (self._thread and self._thread.is_alive()):
			release()

	def latest_jpeg(self):
		"""Return (jpeg bytes, frame number), or None before the first frame."""
		return self._latest

	def _run(self):
		number = 0
		while not self._stopping.is_set():
			ok, frame = self._source.read()
			if not ok:
				self._stopping.wait(0.05)
				continue
			captured_at = self._clock()
			try:
				encoded, jpeg = cv2.imencode(".jpg", frame)
				if encoded:
					number += 1
					self._latest = (jpeg.tobytes(), number)
				self._on_frame(frame, captured_at)
			except Exception:
				# No update reaches the guard, so it treats the frames as stale.
				log.exception("frame processing failed")
