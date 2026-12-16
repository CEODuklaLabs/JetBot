"""Find a black line in a camera frame and say which directions to block."""

from collections import namedtuple

import cv2
import numpy as np

# True means "block this direction".
Detection = namedtuple("Detection", "forward left right")


class LineDetector:
	def __init__(
		self,
		dark_ratio=0.72,
		floor_percentile=75,
		roi_top=0.55,
		min_area=0.01,
		min_zone=0.03,
		min_edge=0.3,
		min_brightness=40,
	):
		# Dark means darker than dark_ratio times the floor brightness.
		self.dark_ratio = dark_ratio
		self.floor_percentile = floor_percentile
		self.roi_top = roi_top
		self.min_area = min_area
		self.min_zone = min_zone
		self.min_edge = min_edge
		self.min_brightness = min_brightness

	def detect(self, frame_bgr):
		top = int(frame_bgr.shape[0] * self.roi_top)
		gray = cv2.cvtColor(frame_bgr[top:], cv2.COLOR_BGR2GRAY)
		gray = cv2.GaussianBlur(gray, (5, 5), 0)
		if gray.mean() < self.min_brightness:
			return Detection(True, True, True)

		# A high percentile stays on the floor even when a wide line fills the view.
		threshold = self.dark_ratio * np.percentile(gray, self.floor_percentile)
		dark = (gray < threshold).astype(np.uint8)
		edges = cv2.dilate(cv2.Canny(gray, 30, 90), np.ones((5, 5), np.uint8)) > 0
		# Image borders are not eroded, so they do not count as component outline.
		outline = (dark > 0) & (cv2.erode(dark, np.ones((3, 3), np.uint8)) == 0)

		height, width = gray.shape
		third = width // 3
		zone_pixels = self.min_zone * height * third
		forward = left = right = False
		count, labels, stats, _ = cv2.connectedComponentsWithStats(dark)
		for label in range(1, count):
			area = stats[label, cv2.CC_STAT_AREA]
			if area < self.min_area * height * width:
				continue
			component = labels == label
			border = component & outline
			if border.any() and edges[border].mean() < self.min_edge:
				continue  # soft transition, most likely a shadow

			in_left = np.count_nonzero(component[:, :third])
			in_center = np.count_nonzero(component[:, third : width - third])
			in_right = np.count_nonzero(component[:, width - third :])
			if in_center >= min(zone_pixels, 0.3 * area):
				forward = True
			else:
				left = left or in_left >= min(zone_pixels, in_left + in_right)
				right = right or in_right >= min(zone_pixels, in_left + in_right)
		return Detection(forward, left, right)
