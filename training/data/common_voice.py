"""Keeps a part of Common Voice (CC0) without storing its archive: the server reads it once, as it arrives, and saves only the clips chosen.

  python common_voice.py JOB --hours 100 [--short 30]      the link is in JOB/link.json, and lasts 12 hours. Needs only Python

The lists come first in the archive, so the clips are chosen before the sounds arrive. Only clips that people confirmed, and nobody rejected.
JOB gets clips/*.mp3 as they are, and list.jsonl at the end: a work with a list is finished. After a stop, the same command reads the archive
again and keeps the clips already there. The key of the site never goes to the server, only this link.

It is forbidden to look for who the speakers are or to share the clips again: the list only has a short code for each voice."""
import argparse, csv, hashlib, io, json, shutil, tarfile, time, urllib.request, unicodedata
from collections import Counter
from pathlib import Path

PER_VOICE = 40              # clips: 21,000 people, but some recorded thousands
SHORTEST, LONGEST, SHORT = 1.0, 15.0, 3.0       # seconds
FREE = 20                   # GB of disk to leave (D122)


class Archive(io.RawIOBase):
    """The remote file, read from start to end. When the connection breaks, it goes on from the same byte."""
    def __init__(self, url, size, tries=20):
        self.url, self.size, self.tries, self.at, self.answer = url, size, tries, 0, None
        self.digest = hashlib.sha256()

    def readable(self):
        return True

    def readinto(self, buffer):
        for attempt in range(self.tries):
            if self.at >= self.size:
                return 0
            try:
                if self.answer is None:
                    self.answer = urllib.request.urlopen(urllib.request.Request(self.url, headers={"Range": f"bytes={self.at}-"}), timeout=60)
                    if self.answer.status != 206:
                        raise SystemExit("The site does not give parts of the file: a broken connection would mix them up")
                data = self.answer.read(len(buffer))
                if data:
                    buffer[:len(data)] = data
                    self.at += len(data)
                    self.digest.update(data)
                    return len(data)
            except urllib.error.HTTPError as problem:
                if problem.code in (401, 403, 404):
                    raise SystemExit(f"The link is refused ({problem.code}): it has probably expired, a new one is needed")
            except OSError:
                pass
            self.answer = None
            time.sleep(min(60, 2 ** attempt))
        raise SystemExit(f"The connection broke {self.tries} times in a row at byte {self.at}")


def key(text):
    return hashlib.sha256(text.encode()).hexdigest()


def tidy(text):
    """One way to write each letter: 1% of the texts have "é" in two characters (e + accent), and 11% have ’ for '."""
    return " ".join(unicodedata.normalize("NFC", text).replace("’", "'").split())


def choose(rows, seconds, hours, short):
    """The clips to keep. The order comes from their name: nobody picks, and a second run gives the same. Each sentence once.
    short: hours that should come from clips under 3 seconds, which ordinary French lacks."""
    fine = [r for r in rows if int(r["up_votes"] or 0) >= 2 and int(r["down_votes"] or 0) == 0 and not r.get("segment")
            and SHORTEST <= seconds.get(r["path"], 0) <= LONGEST and r["sentence"].strip()]
    fine.sort(key=lambda r: key(r["path"]))
    voices, said, out = Counter(), set(), []
    total = 0
    # When there are not enough short clips, the others fill the hours
    for goal, some in ((short, [r for r in fine if seconds[r["path"]] < SHORT]), (hours, [r for r in fine if seconds[r["path"]] >= SHORT])):
        for r in some:
            if total >= goal * 3600:
                break
            sentence = " ".join(r["sentence"].lower().split())
            if voices[r["client_id"]] >= PER_VOICE or sentence in said:
                continue
            voices[r["client_id"]] += 1
            said.add(sentence)
            total += seconds[r["path"]]
            out.append({"id": r["path"].removesuffix(".mp3"), "file": r["path"], "seconds": seconds[r["path"]], "text": tidy(r["sentence"].strip()), "voice": key(r["client_id"])[:12]})
    return out


def table(file):
    return csv.DictReader(io.TextIOWrapper(io.BytesIO(file.read()), encoding="utf-8", newline=""), delimiter="\t", quoting=csv.QUOTE_NONE)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("job", type=Path); p.add_argument("--hours", type=float, default=100); p.add_argument("--short", type=float, default=30)
    a = p.parse_args()
    if (a.job / "list.jsonl").exists():
        return print("Finished already")
    link, folder = json.loads((a.job / "link.json").read_text()), a.job / "clips"
    folder.mkdir(parents=True, exist_ok=True)
    archive = Archive(link["downloadUrl"], int(link["sizeBytes"]))
    seconds, rows, chosen, wanted, saved, last = {}, [], None, {}, 0, 0
    with tarfile.open(fileobj=io.BufferedReader(archive, 1 << 20), mode="r|gz") as tar:
        for m in tar:
            name = Path(m.name).name
            if name == "clip_durations.tsv":
                seconds = {r["clip"]: int(r["duration[ms]"]) / 1000 for r in table(tar.extractfile(m))}
            elif name == "train.tsv":           # the people of dev.tsv and test.tsv are never in it
                rows = [{k: r[k] for k in ("client_id", "path", "sentence", "up_votes", "down_votes", "segment")} for r in table(tar.extractfile(m))]
            elif name.endswith(".mp3"):
                if chosen is None:
                    if not seconds or not rows:
                        raise SystemExit("The sounds came before the lists: this archive is in another order")
                    chosen = choose(rows, seconds, a.hours, a.short)
                    wanted, rows = {c["file"] for c in chosen}, []
                    print(f"{len(chosen)} clips chosen, {sum(c['seconds'] for c in chosen) / 3600:.1f} h, {len({c['voice'] for c in chosen})} voices, "
                          f"{sum(c['seconds'] for c in chosen if c['seconds'] < SHORT) / 3600:.1f} h under {SHORT:.0f} s", flush=True)
                if name in wanted:
                    path = folder / name
                    if not path.exists() or path.stat().st_size != m.size:
                        part = path.with_suffix(".part")
                        part.write_bytes(tar.extractfile(m).read())
                        part.rename(path)
                    saved += 1
                    if saved % 500 == 0 and shutil.disk_usage(folder).free < FREE * 1e9:
                        raise SystemExit(f"Under {FREE} GB of free disk: stopped")
            if time.time() - last > 60:
                last = time.time()
                print(f"{archive.at / archive.size:.0%} read, {saved} clips saved", flush=True)
    while archive.read(1 << 20):                # the end of the file, for its fingerprint
        pass
    if archive.digest.hexdigest() != link["checksum"]:
        raise SystemExit("The fingerprint of the archive is wrong: nothing is listed")
    there = [c for c in chosen or [] if (folder / c["file"]).exists()]
    if not there or len(there) < 0.99 * len(chosen):
        raise SystemExit(f"Only {len(there)} of {len(chosen or [])} clips were in the archive")
    part = a.job / "list.part"
    part.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in there))
    part.rename(a.job / "list.jsonl")
    (a.job / "link.json").unlink()              # not needed any more
    print(f"Finished: {len(there)} clips, {sum(c['seconds'] for c in there) / 3600:.1f} h")


if __name__ == "__main__":
    main()
