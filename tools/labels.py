"""Labels of recorded sessions. Run: python -m tools.labels [data]

In each data/session-* folder: labels.csv comes from the robot and is never changed,
auto.csv is the suggestion computed here, checked.csv holds what a person confirmed.
"""

import csv
import glob
import os
import sys

import cv2

from jetbot_web.detector import Detection, LineDetector

FIELDS = ("file",) + Detection._fields


def read_labels(path):
	"""Return {file: (forward, left, right)}; empty if there is no such file."""
	if not os.path.exists(path):
		return {}
	with open(path, newline="") as file:
		return {
			row["file"]: tuple(row[key] == "1" for key in Detection._fields)
			for row in csv.DictReader(file)
		}


def write_labels(path, labels):
	# Replace in one step, so an interrupted save cannot lose earlier work.
	temporary = path + ".tmp"
	with open(temporary, "w", newline="") as file:
		writer = csv.writer(file, lineterminator="\n")
		writer.writerow(FIELDS)
		for name in sorted(labels):
			writer.writerow([name] + [int(flag) for flag in labels[name]])
	os.replace(temporary, path)


def sessions(root):
	return sorted(
		path
		for path in glob.glob(os.path.join(root, "session-*"))
		if os.path.isdir(path)
	)


def frames(session):
	return sorted(name for name in os.listdir(session) if name.endswith(".jpg"))


def annotate(session, detector=None):
	"""Write auto.csv for every readable frame of a session; return how many."""
	detector = detector or LineDetector()
	labels = {}
	for name in frames(session):
		image = cv2.imread(os.path.join(session, name))
		if image is not None:
			labels[name] = detector.detect(image)
	write_labels(os.path.join(session, "auto.csv"), labels)
	return len(labels)


class Dataset:
	def __init__(self, root):
		self._sessions = {os.path.basename(path): path for path in sessions(root)}
		self._auto = {}
		self._checked = {}
		for session, path in self._sessions.items():
			self._auto[session] = read_labels(os.path.join(path, "auto.csv"))
			self._checked[session] = read_labels(os.path.join(path, "checked.csv"))
		self._frames = [
			(session, name)
			for session, path in self._sessions.items()
			for name in frames(path)
		]
		self._known = set(self._frames)

	def items(self):
		result = []
		for session, name in self._frames:
			checked = self._checked[session].get(name)
			flags = checked or self._auto[session].get(name, (False, False, False))
			item = {"session": session, "file": name, "checked": checked is not None}
			item.update(zip(Detection._fields, flags))
			result.append(item)
		return result

	def path(self, session, name):
		"""Image path of a known frame; KeyError for anything else."""
		if (session, name) not in self._known:
			raise KeyError(name)
		return os.path.join(self._sessions[session], name)

	def save(self, session, name, flags):
		self.path(session, name)
		self._checked[session][name] = tuple(flags)
		path = os.path.join(self._sessions[session], "checked.csv")
		write_labels(path, self._checked[session])


def main():
	root = sys.argv[1] if len(sys.argv) > 1 else "data"
	for session in sessions(root):
		count = annotate(session)
		labels = read_labels(os.path.join(session, "auto.csv")).values()
		totals = [sum(column) for column in zip(*labels)] or [0, 0, 0]
		print(
			f"{os.path.basename(session)}: {count} snímků, vpřed {totals[0]}, "
			f"vlevo {totals[1]}, vpravo {totals[2]}, nic {sum(not any(f) for f in labels)}"
		)


if __name__ == "__main__":
	main()
