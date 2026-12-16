import os
import signal
import subprocess
import sys
import unittest

from jetbot_web.__main__ import handle_stop_signals

ROOT = os.path.join(os.path.dirname(__file__), "..")


class FakeSignals:
	SIGTERM, SIGHUP, SIGQUIT = 15, 1, 3
	SIG_IGN = 1

	def __init__(self, ignored=()):
		self.ignored = ignored
		self.handled = []

	def getsignal(self, number):
		return self.SIG_IGN if number in self.ignored else 0

	def signal(self, number, handler):
		self.handled.append(number)


class StopSignalsTest(unittest.TestCase):
	def test_lost_terminal_and_quit_run_the_cleanup_too(self):
		signals = FakeSignals()
		handle_stop_signals(signals)
		self.assertEqual(sorted(signals.handled), [1, 3, 15])

	def test_nohup_stays_in_charge_of_a_lost_terminal(self):
		signals = FakeSignals(ignored=(FakeSignals.SIGHUP,))
		handle_stop_signals(signals)
		self.assertEqual(sorted(signals.handled), [3, 15])

	@unittest.skipUnless(hasattr(signal, "SIGHUP"), "needs Linux")
	def test_hangup_really_runs_finally(self):
		program = (
			"import time\n"
			"from jetbot_web.__main__ import handle_stop_signals\n"
			"handle_stop_signals()\n"
			"try:\n"
			"	print('ready', flush=True)\n"
			"	time.sleep(30)\n"
			"finally:\n"
			"	print('motors stopped', flush=True)\n"
		)
		process = subprocess.Popen(
			[sys.executable, "-c", program], cwd=ROOT, stdout=subprocess.PIPE
		)
		self.addCleanup(process.stdout.close)
		self.addCleanup(process.kill)
		self.assertEqual(process.stdout.readline().strip(), b"ready")
		process.send_signal(signal.SIGHUP)
		self.assertEqual(process.stdout.readline().strip(), b"motors stopped")
		process.wait(timeout=10)


if __name__ == "__main__":
	unittest.main()
