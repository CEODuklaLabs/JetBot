"""What the network learns from: rule for labels, split into parts, mirroring."""

# In every five blocks of frames the fourth one tunes and the fifth one tests.
PARTS = ("train", "train", "train", "val", "test")


def training_flags(flags):
	"""A line across the whole view blocks only forward, so the robot can turn."""
	return (True, False, False) if all(flags) else tuple(flags)


def split(names, block=50, gap=5):
	"""Return {name: "train", "val", "test" or None} for the frames of one session.

	Whole blocks, because neighbouring frames are nearly the same picture. Training
	frames closer than `gap` to a tuning or test block are left out (None).
	"""
	names = sorted(names)
	parts = [PARTS[(number // block) % len(PARTS)] for number in range(len(names))]
	result = {}
	for number, name in enumerate(names):
		near = parts[max(0, number - gap) : number + gap + 1]
		leaks = parts[number] == "train" and any(part != "train" for part in near)
		result[name] = None if leaks else parts[number]
	return result


def mirror(image, flags):
	"""Flip a picture left to right; left and right swap with it."""
	forward, left, right = flags
	return image[:, ::-1].copy(), (forward, right, left)
