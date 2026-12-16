import json
import threading
import unittest
from http.client import HTTPConnection

from jetbot_web.detector import Detection
from jetbot_web.guard import Guard
from jetbot_web.server import make_server


class FakeMotors:
	def set(self, left, right):
		pass

	def stop(self):
		pass


class SpyGuard(Guard):
	def __init__(self):
		super().__init__(FakeMotors(), clock=lambda: 1.0)
		self.drives = 0
		self.stops = 0

	def drive(self, client, direction, speed):
		self.drives += 1
		return super().drive(client, direction, speed)

	def stop(self):
		self.stops += 1
		super().stop()


class FakeCamera:
	def latest_jpeg(self):
		return b"\xff\xd8fake", 1


class FakeRecorder:
	recording = False

	def start(self):
		self.recording = True

	def stop(self):
		self.recording = False

	def status(self):
		return {"recording": self.recording, "saved": 4}


class ServerTest(unittest.TestCase):
	def setUp(self):
		self.guard = SpyGuard()
		self.recorder = FakeRecorder()
		self.server = make_server(
			self.guard, FakeCamera(), self.recorder, host="127.0.0.1", port=0
		)
		threading.Thread(target=self.server.serve_forever, daemon=True).start()
		self.addCleanup(self.server.server_close)
		self.addCleanup(self.server.shutdown)

	def request(self, method, path, body=None, content_type="application/json"):
		connection = HTTPConnection(*self.server.server_address, timeout=5)
		self.addCleanup(connection.close)
		headers = {"Content-Type": content_type} if body is not None else {}
		connection.request(method, path, body, headers)
		response = connection.getresponse()
		return response.status, response.read()

	def drive(self, direction="forward", content_type="application/json"):
		body = json.dumps({"client": "a", "direction": direction, "speed": 0.3})
		status, data = self.request("POST", "/api/drive", body, content_type)
		return status, json.loads(data.decode())

	def clear_view(self):
		self.guard.update(Detection(False, False, False), 1.0)

	def test_drive_ok(self):
		self.clear_view()
		self.assertEqual(self.drive(), (200, {"result": "ok"}))

	def test_drive_blocked(self):
		self.assertEqual(self.drive(), (409, {"result": "blocked"}))

	def test_bad_json(self):
		for body in ["{nope", "[1]", '{"direction": "forward", "speed": 0.3}', ""]:
			status, _ = self.request("POST", "/api/drive", body)
			self.assertEqual(status, 400, body)
		self.assertEqual(self.guard.drives, 0)

	def test_unknown_direction(self):
		self.clear_view()
		self.assertEqual(self.drive("up")[0], 400)

	def test_foreign_page_cannot_drive(self):
		# A form on another website can only send "simple" content types.
		self.clear_view()
		self.assertEqual(self.drive(content_type="text/plain")[0], 400)
		self.assertEqual(self.guard.drives, 0)

	def test_stop(self):
		status, _ = self.request("POST", "/api/stop", "{}")
		self.assertEqual(status, 200)
		self.assertEqual(self.guard.stops, 1)

	def test_status(self):
		status, data = self.request("GET", "/api/status?client=a")
		self.assertEqual(status, 200)
		self.assertTrue(json.loads(data.decode())["blocked"]["forward"])

	def test_record_on_and_off(self):
		status, _ = self.request("POST", "/api/record", '{"on": true}')
		self.assertEqual((status, self.recorder.recording), (200, True))
		_, data = self.request("GET", "/api/status?client=a")
		self.assertEqual(json.loads(data.decode())["saved"], 4)
		self.assertTrue(json.loads(data.decode())["recording"])
		status, _ = self.request("POST", "/api/record", '{"on": false}')
		self.assertEqual((status, self.recorder.recording), (200, False))

	def test_record_rejects_bad_input(self):
		for body, content_type in [
			('{"on": "yes"}', "application/json"),
			("[]", "application/json"),
			('{"on": true}', "text/plain"),
		]:
			status, _ = self.request("POST", "/api/record", body, content_type)
			self.assertEqual(status, 400, body)
		self.assertFalse(self.recorder.recording)

	def test_page_files(self):
		for path in ["/", "/app.js"]:
			status, data = self.request("GET", path)
			self.assertEqual(status, 200, path)
			self.assertTrue(data)

	def test_unknown_path(self):
		for path in ["/nothing", "/../guard.py", "/static/../guard.py"]:
			self.assertEqual(self.request("GET", path)[0], 404, path)

	def test_stream_sends_frame(self):
		connection = HTTPConnection(*self.server.server_address, timeout=5)
		self.addCleanup(connection.close)
		connection.request("GET", "/stream.mjpg")
		response = connection.getresponse()
		self.assertIn("multipart/x-mixed-replace", response.getheader("Content-Type"))
		self.assertIn(b"\xff\xd8fake", response.read(64))


if __name__ == "__main__":
	unittest.main()
