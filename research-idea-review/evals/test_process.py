import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from process_utils import wait_process


class ProcessTests(unittest.TestCase):
    def test_timeout_reaps_child(self):
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=True)
        with self.assertRaises(subprocess.TimeoutExpired):
            wait_process(process, .1)
        self.assertIsNotNone(process.poll())

    def test_parent_sigterm_cleans_child_group(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'child.pid'
            program = '''import subprocess, sys
from pathlib import Path
from process_utils import wait_process
p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], start_new_session=True)
Path(sys.argv[1]).write_text(str(p.pid))
try:
    wait_process(p, 60)
except KeyboardInterrupt:
    raise SystemExit(2)
'''
            parent = subprocess.Popen([sys.executable, '-c', program, str(path)], cwd=Path(__file__).parent)
            try:
                deadline = time.monotonic() + 5
                while not path.exists() and time.monotonic() < deadline:
                    time.sleep(.01)
                self.assertTrue(path.exists())
                time.sleep(.05)
                child_pid = int(path.read_text())
                parent.send_signal(signal.SIGTERM)
                self.assertEqual(parent.wait(timeout=5), 2)
                with self.assertRaises(ProcessLookupError):
                    os.kill(child_pid, 0)
            finally:
                if parent.poll() is None:
                    parent.kill()
                    parent.wait()


if __name__ == '__main__':
    unittest.main()
