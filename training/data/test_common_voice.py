"""uv run python -m unittest training.data.test_common_voice"""
import contextlib, hashlib, io, json, sys, tarfile, tempfile, threading, unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from . import common_voice as cv


def row(i, voice="v", sentence=None, up=2, down=0):
    return {"client_id": voice, "path": f"c{i}.mp3", "sentence": sentence or f'Phrase "{i}', "up_votes": str(up), "down_votes": str(down), "segment": ""}


class Choice(unittest.TestCase):
    def test_who_and_what_is_kept(self):
        rows = [row(i, voice=f"v{i % 5}") for i in range(1000)] + [row(2000, "a", down=1), row(2001, "b", up=1), row(2002, "c", "phrase  \"1"), row(2003, "d")]
        seconds = {r["path"]: 5.0 for r in rows} | {"c2003.mp3": 60.0}
        out = cv.choose(rows, seconds, 100, 0)
        self.assertEqual(max(cv.Counter(c["voice"] for c in out).values()), cv.PER_VOICE)
        self.assertFalse({"c2000", "c2001", "c2003"} & {c["id"] for c in out})
        self.assertEqual(len({c["text"].lower() for c in out}), len(out))
        self.assertNotIn("v1", {c["voice"] for c in out})

    def test_the_short_ones_have_their_share(self):
        rows = [row(i, voice=f"v{i}") for i in range(8000)]
        out = cv.choose(rows, {r["path"]: 2.0 if i % 2 else 6.0 for i, r in enumerate(rows)}, 3, 1)
        hours = lambda short: sum(c["seconds"] for c in out if (c["seconds"] < 3) == short) / 3600
        self.assertAlmostEqual(hours(True), 1, 1)
        self.assertAlmostEqual(hours(False), 2, 1)
        out = cv.choose(rows, {r["path"]: 2.0 if i < 100 else 6.0 for i, r in enumerate(rows)}, 3, 1)      # too few short ones
        self.assertAlmostEqual(hours(True) + hours(False), 3, 1)


class Whole(unittest.TestCase):
    """A small archive, from a server that cuts the connection again and again."""
    def test_broken_connections(self):
        data, rows = io.BytesIO(), [row(i, f"v{i}") for i in range(300)]
        with tarfile.open(fileobj=data, mode="w:gz") as tar:
            def add(name, content):
                m = tarfile.TarInfo(f"fr/{name}"); m.size = len(content); tar.addfile(m, io.BytesIO(content))
            add("clip_durations.tsv", ("clip\tduration[ms]\n" + "".join(f"{r['path']}\t4000\n" for r in rows)).encode())
            add("train.tsv", ("\t".join(rows[0]) + "\n" + "".join("\t".join(r.values()) + "\n" for r in rows)).encode())
            for r in rows:
                add(f"clips/{r['path']}", hashlib.sha256(r["path"].encode()).digest() * 40)
        data = data.getvalue()

        class Cuts(BaseHTTPRequestHandler):
            def do_GET(self):
                start = int(self.headers["Range"][6:-1])
                self.send_response(206); self.send_header("Content-Length", str(len(data) - start)); self.end_headers()
                self.wfile.write(data[start:start + len(data) // 3])
            def log_message(self, *a):
                pass

        server = HTTPServer(("127.0.0.1", 0), Cuts)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        before, cv.time.sleep = cv.time.sleep, lambda s: None
        cv.FREE, free = 0, cv.FREE
        try:
            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
                job, link = Path(folder), {"downloadUrl": f"http://127.0.0.1:{server.server_port}/", "sizeBytes": str(len(data)), "checksum": "wrong"}
                sys.argv = ["common_voice.py", folder, "--hours", "0.1", "--short", "0"]
                (job / "link.json").write_text(json.dumps(link))
                with self.assertRaises(SystemExit):
                    cv.main()
                self.assertFalse((job / "list.jsonl").exists())
                (job / "link.json").write_text(json.dumps(link | {"checksum": hashlib.sha256(data).hexdigest()}))
                cv.main()
                kept = [json.loads(l) for l in (job / "list.jsonl").read_text().splitlines()]
                self.assertEqual(len(kept), 90)
                for c in kept:
                    self.assertEqual((job / "clips" / c["file"]).read_bytes(), hashlib.sha256(c["file"].encode()).digest() * 40)
                self.assertFalse((job / "link.json").exists())
        finally:
            cv.time.sleep, cv.FREE = before, free
            server.shutdown()


if __name__ == "__main__":
    unittest.main()
