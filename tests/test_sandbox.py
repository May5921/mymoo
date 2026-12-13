import unittest
from unittest.mock import patch
from backend import sandbox
class SandboxTest(unittest.TestCase):
    def test_disabled_and_pinned_image(self):
        with patch.dict("os.environ",{"MAY_SANDBOX_ENABLED":"0","MAY_SANDBOX_IMAGE":"sha256:"+"a"*64}):
            self.assertIsNone(sandbox.config())
            with self.assertRaises(ValueError):sandbox.run("print(1)")
        with patch.dict("os.environ",{"MAY_SANDBOX_ENABLED":"1","MAY_SANDBOX_IMAGE":"python:latest"}):
            self.assertIsNone(sandbox.config())
    def test_command_constraints(self):
        cmd=sandbox.command("/usr/bin/podman","sha256:"+"a"*64,"may-exec-test")
        for value in ("--network=none","--read-only","--pull=never","--cap-drop=ALL","--memory=192m","--pids-limit=32","--timeout=12","--user=65534:65534"):
            self.assertIn(value,cmd)
        self.assertNotIn("--privileged",cmd)
        self.assertNotIn("-v",cmd)
        with patch.dict("os.environ",{"MAY_API_KEY":"secret","SERPER_KEY":"secret"}):
            self.assertNotIn("MAY_API_KEY",sandbox.environment())
            self.assertNotIn("SERPER_KEY",sandbox.environment())
