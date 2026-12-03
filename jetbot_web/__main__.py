"""Start the robot: python3 -m jetbot_web

The neural network decides what to block; --opencv uses the old detector instead.
"""

import argparse
import logging
import os
import signal
import sys
import threading

from .camera import Camera
from .detector import LineDetector
from .guard import Guard
from .motors import I2CBus, Motors
from .netdetector import NetDetector
from .recorder import Recorder
from .server import make_server

# Outside the code directory, so deploying new code never touches the photos.
DATA = os.path.expanduser("~/jetbot-data")
MODELS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models")

log = logging.getLogger("jetbot_web")


def watchdog(guard, stopping):
	while not stopping.wait(0.05):
		try:
			guard.tick()
		except Exception:
			log.exception("watchdog could not stop the motors")


def make_detector(arguments):
	parser = argparse.ArgumentParser(prog="python3 -m jetbot_web")
	parser.add_argument("--opencv", action="store_true", help="no neural network")
	if parser.parse_args(arguments).opencv:
		return LineDetector()
	# A network that does not load stops the start: no silent change of detector.
	return NetDetector(
		os.path.join(MODELS, "blocker.onnx"), os.path.join(MODELS, "blocker.json")
	)


def main():
	logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
	detector = make_detector(sys.argv[1:])
	log.info("blocking decided by %s", type(detector).__name__)
	motors = Motors(I2CBus())
	guard = Guard(motors)
	recorder = Recorder(DATA)

	def on_frame(frame, captured_at):
		detection = detector.detect(frame)
		guard.update(detection, captured_at)  # safety first, then the photo
		recorder.offer(frame, detection, captured_at)

	camera = Camera(on_frame)
	stopping = threading.Event()
	# SIGTERM must run the cleanup below, like Ctrl+C does.
	signal.signal(signal.SIGTERM, lambda number, frame: sys.exit(0))
	server = None
	try:
		server = make_server(guard, camera, recorder)
		camera.start()
		threading.Thread(target=watchdog, args=(guard, stopping), daemon=True).start()
		log.info("web control on port %d", server.server_address[1])
		server.serve_forever()
	except KeyboardInterrupt:
		pass
	finally:
		guard.stop()
		stopping.set()
		if server:
			server.closing = True
			server.server_close()
		camera.stop()
		motors.stop()  # again, in case a late request started them


if __name__ == "__main__":
	main()
