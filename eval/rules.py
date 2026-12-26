"""The v0 rules, written in Kotlin in app/rules (D56, D62). Builds them, starts them once, then exchanges one line
of JSON per word:  eval/replay.py eval/rules.py --practice"""
import json, subprocess
from pathlib import Path

APP = Path(__file__).parent.parent / "app"
subprocess.run([APP / "gradlew", "-q", "-p", APP, ":replay:installDist"], check=True)
kotlin = subprocess.Popen([APP / "replay/build/install/replay/bin/replay"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="utf-8")

def decide(state):
    kotlin.stdin.write(json.dumps(state) + "\n")
    kotlin.stdin.flush()
    line = kotlin.stdout.readline()
    if not line:
        raise SystemExit("The Kotlin rules stopped, see the error above")
    return json.loads(line)
