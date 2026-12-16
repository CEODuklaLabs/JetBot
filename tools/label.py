"""Web page to check the labels: python -m tools.label [data], then open the address."""

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from jetbot_web.detector import Detection
from tools.labels import Dataset, annotate, sessions

HERE = os.path.dirname(os.path.abspath(__file__))
PAGES = {
	"/": ("label.html", "text/html; charset=utf-8"),
	"/label.js": ("label.js", "text/javascript; charset=utf-8"),
}


def make_server(dataset, port=8090):
	saving = threading.Lock()  # two saves at once would share one temporary file

	class Handler(BaseHTTPRequestHandler):
		def do_GET(self):
			if self.path in PAGES:
				name, kind = PAGES[self.path]
				self._send_file(os.path.join(HERE, name), kind)
			elif self.path == "/api/items":
				self._send(
					200, "application/json", json.dumps(dataset.items()).encode()
				)
			elif self.path.startswith("/image/"):
				try:
					_, _, session, name = self.path.split("/")
					self._send_file(dataset.path(session, name), "image/jpeg")
				except (KeyError, ValueError):
					self.send_error(404)
			else:
				self.send_error(404)

		def do_POST(self):
			# Always read the body, otherwise the client can get a connection reset.
			body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
			if self.path != "/api/save":
				self.send_error(404)
				return
			try:
				if self.headers.get("Content-Type") != "application/json":
					raise ValueError("expected JSON")
				data = json.loads(body.decode())
				flags = [data[key] for key in Detection._fields]
				if not all(isinstance(flag, bool) for flag in flags):
					raise TypeError("flags must be true or false")
				with saving:
					dataset.save(data["session"], data["file"], flags)
			except (KeyError, TypeError, ValueError):
				self.send_error(400)
				return
			except OSError:
				self.send_error(500)
				return
			self._send(200, "application/json", b"{}")

		def _send_file(self, path, kind):
			with open(path, "rb") as file:
				self._send(200, kind, file.read())

		def _send(self, status, kind, body):
			self.send_response(status)
			self.send_header("Content-Type", kind)
			self.send_header("Content-Length", str(len(body)))
			self.send_header("Cache-Control", "no-store")
			self.end_headers()
			self.wfile.write(body)

		def log_message(self, format, *args):
			pass

	# Threads, because browsers hold idle connections open.
	return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
	root = sys.argv[1] if len(sys.argv) > 1 else "data"
	for session in sessions(root):
		if not os.path.exists(os.path.join(session, "auto.csv")):
			print("annotating", session)
			annotate(session)
	dataset = Dataset(root)
	server = make_server(dataset)
	print(f"{len(dataset.items())} snímků, otevři http://127.0.0.1:8090")
	try:
		server.serve_forever()
	except KeyboardInterrupt:
		pass
	finally:
		server.server_close()


if __name__ == "__main__":
	main()
