"""The neural network that says which directions to block."""

import cv2
import numpy as np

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
