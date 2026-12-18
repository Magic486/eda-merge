"""Small CLI transport for disposable, local JLCEDA Pro sessions."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess


def locate():
    override = os.environ.get("LCEDA_CLI")
    if override:
        return override
    return shutil.which("lceda-pro") or str(Path(os.environ.get("LOCALAPPDATA", "")) /
                                             "Programs/LCEDA-Pro/lceda-pro.exe")


def call(*args, timeout=90):
    p = subprocess.run([locate(), *args], capture_output=True, timeout=timeout,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        reply = json.loads(p.stdout.decode("utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError("CLI did not return JSON: " + p.stderr.decode("utf8","replace")[:300]) from exc
    if p.returncode or not reply.get("ok"):
        raise RuntimeError(str(reply.get("error", "CLI failed")))
    return reply["value"]


@contextmanager
def session(manifest):
    result = call("open","--path",str(manifest.resolve()),"--headless","true")
    sid = result["sessionId"]
    if not result.get("headless") or Path(result["path"]).resolve() != manifest.resolve():
        raise RuntimeError("Unexpected CLI session, refusing to edit")
    try:
        yield sid
    finally:
        call("session","close","--session",sid,"--destroy","true")


def snapshot(manifest, args):
    with session(manifest) as sid:
        # Allow cold starts plus the document, disk and consistency waits.
        # A timed-out invocation may still be running. Never replay it in place.
        return call("invoke","--session",sid,"--timeout","150000",
                    "--code-file",str(Path(__file__).with_name("snapshot.js")),
                    "--args",json.dumps(args,ensure_ascii=True,separators=(",",":")),timeout=180)
