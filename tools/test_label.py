import json
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from tools.label import make_server
from tools.labels import Dataset, annotate
from tools.test_labels import make_session


class LabelServerTest(unittest.TestCase):
	def setUp(self):
		self.root = tempfile.mkdtemp()
		self.addCleanup(shutil.rmtree, self.root, True)
		annotate(make_session(self.root, "session-a", line_at=(1,)))
		self.server = make_server(Dataset(self.root), port=0)
		threading.Thread(target=self.server.serve_forever, daemon=True).start()
		self.addCleanup(self.server.server_close)
		self.addCleanup(self.server.shutdown)
		self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

	def get(self, path):
		with urllib.request.urlopen(self.url + path, timeout=5) as response:
			return response.headers["Content-Type"], response.read()

	def status(self, path, data=None, content_type="application/json"):
		request = urllib.request.Request(
			self.url + path, data, {"Content-Type": content_type}
		)
		try:
			with urllib.request.urlopen(request, timeout=5) as response:
				return response.status
		except urllib.error.HTTPError as error:
			return error.code

	def body(self, **changes):
		data = {
			"session": "session-a",
			"file": "000002.jpg",
			"forward": False,
			"left": True,
			"right": False,
		}
		data.update(changes)
		return json.dumps(data).encode()

	def test_listens_only_on_this_computer(self):
		self.assertEqual(self.server.server_address[0], "127.0.0.1")

	def test_serves_page_script_items_and_image(self):
		self.assertIn("text/html", self.get("/")[0])
		self.assertIn("javascript", self.get("/label.js")[0])
		items = json.loads(self.get("/api/items")[1])
		self.assertEqual([item["forward"] for item in items], [False, True])
		kind, image = self.get("/image/session-a/000002.jpg")
		self.assertEqual((kind, image[:2]), ("image/jpeg", b"\xff\xd8"))

	def test_save(self):
		self.assertEqual(self.status("/api/save", self.body()), 200)
		item = Dataset(self.root).items()[1]
		self.assertEqual((item["left"], item["checked"]), (True, True))

	def test_rejects_unknown_paths(self):
		for path in ("/image/session-a/auto.csv", "/image/../x/y", "/labels.py"):
			self.assertEqual(self.status(path), 404, path)

	def test_rejects_bad_save(self):
		for body in (
			b"nonsense",
			b"[]",
			self.body(file="nope.jpg"),
			self.body(left="yes"),
		):
			self.assertEqual(self.status("/api/save", body), 400, body)
		# A foreign web page cannot send JSON here without the browser asking first.
		self.assertEqual(self.status("/api/save", self.body(), "text/plain"), 400)
		self.assertFalse(Dataset(self.root).items()[1]["checked"])


if __name__ == "__main__":
	unittest.main()
