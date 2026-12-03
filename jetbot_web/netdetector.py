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

	def __init__(self, model_path, thresholds_path, min_brightness=40):
		with open(thresholds_path) as file:
			thresholds = json.load(file)
		self._thresholds = np.array([thresholds[key] for key in Detection._fields])
		self.min_brightness = min_brightness
		self._net = cv2.dnn.readNetFromONNX(model_path)
		# One run now, so a network this OpenCV cannot run fails at the start.
		self._probabilities(np.zeros((360, 640, 3), np.uint8))

	def detect(self, frame_bgr):
		top = int(frame_bgr.shape[0] * ROI_TOP)
		if (
			cv2.cvtColor(frame_bgr[top:], cv2.COLOR_BGR2GRAY).mean()
			< self.min_brightness
		):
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
