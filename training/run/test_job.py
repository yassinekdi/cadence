import tempfile, unittest

from training.run import job


class Job(unittest.TestCase):
    """On this computer, with a shell in place of the machine."""

    def run_it(self, command, **k):
        with tempfile.TemporaryDirectory() as folder:
            job.start(None, "t", command, folder)
            return job.watch(None, "t", folder=folder, every=0.3, **k)

    def test_ends(self):
        self.assertEqual(self.run_it("sleep 0.5; echo fine")[0], "DONE")
        what, why, state = self.run_it("echo before; exit 7")
        self.assertEqual((what, why), ("FAILED", "code 7"))
        self.assertIn("before", state["last"])

    def test_an_error_in_the_log_does_not_wait_for_the_end(self):
        what, why, _ = self.run_it("echo 'RuntimeError: CUDA out of memory'; sleep 4")
        self.assertEqual(what, "ERROR")
        self.assertIn("CUDA", why)

    def test_harmless_lines(self):
        for line in ("0 errors", "UserWarning: old", "loss 0.3, error 0.12", "installing pyerror 1.2"):
            self.assertIsNone(job.WRONG.search(line), line)
        for line in ("Traceback (most recent call last):", "ERROR: No matching distribution", "error: Failed to fetch", "bash: uv: command not found", "torch.OutOfMemoryError: CUDA"):
            self.assertTrue(job.WRONG.search(line), line)

    def test_idle(self):
        quiet = {"cpu": 10.0, "disk": 0, "net": 0, "gpu": 0, "size": 5}
        self.assertFalse(job.works(quiet, quiet | {"cpu": 10.7, "net": 23_000, "disk": 2_500_000}, 20))        # only our own looks
        for more in ({"cpu": 13.0}, {"gpu": 40}, {"net": 5_000_000}, {"disk": 50_000_000}, {"size": 9}):
            self.assertTrue(job.works(quiet, quiet | more, 20), more)
        works, job.works = job.works, lambda *_: False
        try:
            self.assertEqual(self.run_it("sleep 4", idle=1)[0], "IDLE")
        finally:
            job.works = works
