import sys
import hashlib
import io
import os
import subprocess
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

import lima_runner as runner

REPO = "example/private"


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("builtins.print"))
        self.commands = []
        self.vms = []
        self.runners = []
        self.archive = Mock()
        self.archive.read_bytes.return_value = b"fixture"
        for name, effect in [("command", self.command), ("api", self.api)]:
            p = patch.object(runner, name, side_effect=effect)
            p.start()
            self.addCleanup(p.stop)

    def command(self, *args, data=b"", timeout=120):
        self.commands.append(args)
        if args[1] == "list":
            return "\n".join(self.vms).encode()
        if args[1] == "start":
            self.assertIn("--mount-none", args)
            self.assertIn("--plain", args)
            self.vms.append(next(a.split("=")[1] for a in args if a.startswith("--name=")))
            if getattr(self, "boot_error", False):
                raise RuntimeError("boot")
        elif args[1] == "delete":
            if not getattr(self, "retain_vm", False):
                self.vms.remove(args[-1])
        elif args[1] == "shell" and args[-1] == runner.START:
            self.assertEqual(data, b"example-config\n")
            if getattr(self, "cancel", False):
                raise KeyboardInterrupt
            if getattr(self, "auto_remove", False):
                self.runners.clear()
        else:
            self.assertEqual(args[1], "shell")
            self.assertIn("findmnt", args[6])

    def api(self, path, method="GET", body=None):
        if method == "POST":
            self.runners.append({"name": body["name"], "id": 31})
            if getattr(self, "lost_response", False):
                raise subprocess.TimeoutExpired("gh", 120)
            return {"runner": self.runners[0], "encoded_jit_config": "example-config"}
        if method == "DELETE":
            self.assertTrue(path.endswith("/31"))
            if not getattr(self, "retain_runner", False):
                self.runners.clear()
        elif path == f"repos/{REPO}":
            return {"visibility": getattr(self, "visibility", "private"), "full_name": REPO}
        else:
            return {"total_count": len(self.runners), "runners": self.runners}

    def launch(self):
        return runner.launch(REPO, self.archive, "a" * 64)

    def test_smoke_never_contacts_github(self):
        runner.launch()
        runner.api.assert_not_called()
        self.assertFalse(self.vms)

    def test_normal_cleanup(self):
        self.launch()
        self.assertFalse(self.vms or self.runners)
        self.assertNotIn("example-config", repr(self.commands))

    def test_already_removed(self):
        self.auto_remove = True
        self.launch()
        self.assertFalse(self.runners or self.vms)

    def test_public_repo_refused_before_boot(self):
        self.visibility = "public"
        with self.assertRaises(ValueError):
            self.launch()
        self.assertEqual(len(self.commands), 1)

    def test_partial_boot(self):
        self.boot_error = True
        with self.assertRaisesRegex(RuntimeError, "boot"):
            self.launch()
        self.assertFalse(self.vms or self.runners)

    def test_lost_registration_response(self):
        self.lost_response = True
        with self.assertRaises(subprocess.TimeoutExpired):
            self.launch()
        self.assertFalse(self.vms or self.runners)

    def test_interrupt(self):
        self.cancel = True
        with self.assertRaises(KeyboardInterrupt):
            self.launch()
        self.assertFalse(self.vms or self.runners)

    def test_vm_leak_does_not_skip_deregistration(self):
        self.retain_vm = True
        with self.assertRaisesRegex(RuntimeError, "VM still present"):
            self.launch()
        self.assertFalse(self.runners)

    def test_registration_leak(self):
        self.retain_runner = True
        with self.assertRaisesRegex(RuntimeError, "still registered"):
            self.launch()
        self.assertFalse(self.vms)


@unittest.skipUnless(sys.platform == "linux" and os.getuid() != 0, "Linux guest shell")
class GuestTests(unittest.TestCase):
    def setUp(self):
        self.home = self.enterContext(tempfile.TemporaryDirectory())
        self.env = dict(os.environ, HOME=self.home)
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w:gz") as tar:
            script = b'#!/bin/sh\ntest "$1" = --jitconfig && test "$2" = sample\n'
            info = tarfile.TarInfo("run.sh")
            info.size, info.mode = len(script), 0o700
            tar.addfile(info, io.BytesIO(script))
        self.archive = buf.getvalue()

    def install(self, digest):
        return subprocess.run(
            ["bash", "-c", "set -eu\n" + runner.INSTALL, "install", digest],
            input=self.archive, env=self.env, capture_output=True
        )

    def test_digest_before_extraction(self):
        self.assertNotEqual(self.install("0" * 64).returncode, 0)
        self.assertFalse(os.path.exists(self.home + "/actions/run.sh"))

    def test_guest_launch_with_stub(self):
        result = self.install(hashlib.sha256(self.archive).hexdigest())
        self.assertEqual(result.returncode, 0, result.stderr)
        subprocess.run(["bash", "-c", runner.START], env=self.env,
                       input=b"sample\n", check=True)
