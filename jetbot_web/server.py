"""Web interface: page, video stream and drive commands."""

import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, urlsplit

STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
PAGES = {
	"/": ("index.html", "text/html; charset=utf-8"),
	"/app.js": ("app.js", "text/javascript; charset=utf-8"),
}
MAX_BODY = 1000


class Server(ThreadingMixIn, HTTPServer):
	daemon_threads = True


class Handler(BaseHTTPRequestHandler):
	timeout = 5  # a stalled client must not hold a thread forever

	def do_GET(self):
		url = urlsplit(self.path)
		if url.path in PAGES:
			name, content_type = PAGES[url.path]
			with open(os.path.join(STATIC, name), "rb") as page:
				self._reply(200, page.read(), content_type)
		elif url.path == "/api/status":
			client = parse_qs(url.query).get("client", [""])[0]
			status = self.server.guard.status(client)
			status.update(self.server.recorder.status())
			self._json(200, status)
		elif url.path == "/stream.mjpg":
			self._stream()
		else:
			self._json(404, {"result": "not found"})

	def do_POST(self):
		# Always consume the body: closing with unread data resets the connection.
		try:
			length = int(self.headers.get("Content-Length", 0))
		except ValueError:
			length = 0
		body = self.rfile.read(length) if 0 < length <= MAX_BODY else b""
		if self.path == "/api/stop":
			# Anyone may stop the robot.
			self.server.guard.stop()
			self._json(200, {"result": "ok"})
		elif self.path == "/api/drive":
			self._drive(body)
		elif self.path == "/api/record":
			self._record(body)
		else:
			self._json(404, {"result": "not found"})

	def log_message(self, format, *args):
		pass  # the page polls several times a second

	def _command(self, body):
		if self.headers.get("Content-Type") != "application/json":
			raise ValueError("not JSON")
		return json.loads(body.decode())

	def _record(self, body):
		try:
			on = self._command(body)["on"]
			if not isinstance(on, bool):
				raise TypeError("on must be true or false")
		except (ValueError, KeyError, TypeError):
			self._json(400, {"result": "bad request"})
			return
		try:
			if on:
				self.server.recorder.start()
			else:
				self.server.recorder.stop()
		except OSError:
			self._json(500, {"result": "cannot record"})
		else:
			self._json(200, {"result": "ok"})

	def _drive(self, body):
		try:
			command = self._command(body)
			client = command["client"]
			if not isinstance(client, str) or not client:
				raise ValueError("bad client")
			result = self.server.guard.drive(
				client, command["direction"], command["speed"]
			)
		except (ValueError, KeyError, TypeError):
			self._json(400, {"result": "bad request"})
		except OSError:
			self._json(500, {"result": "motor error"})
		else:
			self._json(200 if result == "ok" else 409, {"result": result})

	def _json(self, status, data):
		self._reply(status, json.dumps(data).encode(), "application/json")

	def _reply(self, status, body, content_type):
		self.send_response(status)
		self.send_header("Content-Type", content_type)
		self.send_header("Content-Length", str(len(body)))
		self.send_header("Cache-Control", "no-store")
		self.end_headers()
		self.wfile.write(body)

	def _stream(self):
		self.send_response(200)
		self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
		self.send_header("Cache-Control", "no-store")
		self.end_headers()
		sent = None
		try:
			while not self.server.closing:
				latest = self.server.camera.latest_jpeg()
				if latest is None or latest[1] == sent:
					time.sleep(0.02)
					continue
				jpeg, sent = latest
				self.wfile.write(
					b"--frame\r\nContent-Type: image/jpeg\r\n"
					+ f"Content-Length: {len(jpeg)}\r\n\r\n".encode()
					+ jpeg
					+ b"\r\n"
				)
		except OSError:
			pass  # the browser went away


def make_server(guard, camera, recorder, host="0.0.0.0", port=8080):
	server = Server((host, port), Handler)
	server.guard = guard
	server.camera = camera
	server.recorder = recorder
	server.closing = False
	return server
