"""The neural network that says which directions to block."""

import json

import cv2
import numpy as np

from .detector import Detection

INPUT_SIZE = (224, 96)  # width, height
ROI_TOP = 0.55
# The pretrained network expects RGB normalised like its original training pictures.
MEAN = np.array((0.485, 0.456, 0.406), np.float32)
STD = np.array((0.229, 0.224, 0.225), np.float32)


def preprocess(frame_bgr):
	"""Turn a camera frame into the network input, shaped (1, 3, height, width)."""
	top = int(frame_bgr.shape[0] * ROI_TOP)
	small = cv2.resize(frame_bgr[top:], INPUT_SIZE, interpolation=cv2.INTER_AREA)
	rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) / 255
	return ((rgb - MEAN) / STD).transpose(2, 0, 1)[np.newaxis].astype(np.float32)


class NetDetector:
	"""Same interface as LineDetector, decided by the trained network."""

	def __init__(self, model_path, thresholds_path, min_brightness=40, min_texture=3.0):
		with open(thresholds_path) as file:
			thresholds = json.load(file)
		values = [thresholds[key] for key in Detection._fields]
		# A wrong value would silently never block. NaN fails the comparison too.
		if not all(type(v) in (int, float) and 0 < v < 1 for v in values):
			raise ValueError(
				f"{thresholds_path}: every threshold must be a number between 0 and 1"
			)
		self._thresholds = np.array(values)
		self.min_brightness = min_brightness
		# The recorded floor never had a standard deviation under 4.4.
		self.min_texture = min_texture
		self._net = cv2.dnn.readNetFromONNX(model_path)
		# One run now, so a network this OpenCV cannot run fails at the start.
		self._probabilities(np.zeros((360, 640, 3), np.uint8))

	def detect(self, frame_bgr):
		top = int(frame_bgr.shape[0] * ROI_TOP)
		gray = cv2.cvtColor(frame_bgr[top:], cv2.COLOR_BGR2GRAY)
		# Small, so that camera noise does not look like something in the picture.
		small = cv2.resize(gray, INPUT_SIZE, interpolation=cv2.INTER_AREA)
		# Dark, or one flat surface: the camera is covered or sees something unknown.
		if gray.mean() < self.min_brightness or small.std() < self.min_texture:
			return Detection(True, True, True)
		probabilities = self._probabilities(frame_bgr)
		return Detection(*(bool(v) for v in probabilities >= self._thresholds))

	def _probabilities(self, frame_bgr):
		self._net.setInput(preprocess(frame_bgr))
		logits = self._net.forward().reshape(len(Detection._fields))
		# Broken numbers must block: not a number is never >= a threshold.
		if not np.isfinite(logits).all():
			return np.full(len(logits), np.inf)
		return 1 / (1 + np.exp(-logits))
