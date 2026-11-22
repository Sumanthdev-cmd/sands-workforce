"""Apply the early-checkout patch to the current backend and verify readiness."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

ROOT = Path("/home/ubuntu/sands-workforce")
from integrate import integrate
SERVICES = Path("backend/app/services")
EXISTING = (SERVICES / "attendance_grid.py",)
FILES = EXISTING
RESTART = ["sudo", "-n", "systemctl", "restart", "sands-backend"]


def ready():
    for _ in range(20):
        try:
            with urlopen("http://127.0.0.1:8000/api/v1/health/ready", timeout=3) as response:
                if json.load(response).get("status") == "ready":
                    return
        except (OSError, ValueError):
            pass
        time.sleep(2)
    raise RuntimeError("Backend readiness check failed.")


def replace(source, target):
    fd, path = tempfile.mkstemp(prefix=".early-checkout-", dir=target.parent)
    os.close(fd)
    try:
        shutil.copy2(source, path)
        os.replace(path, target)
    finally:
        Path(path).unlink(missing_ok=True)


def install():
    backup_root = ROOT / "backups"
    with tempfile.TemporaryDirectory(prefix="sands-early-checkout-") as directory:
        staged = Path(directory)
        for rel in FILES:
            if (ROOT / rel).exists():
                (staged / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, staged / rel)
        original=(staged / EXISTING[0]).read_text(encoding="utf-8")
        updated=integrate(original)
        if updated==original:
            ready();print("ATTENDANCE FINAL ROSTER FIX ALREADY INSTALLED");return
        (staged / EXISTING[0]).write_text(updated,encoding="utf-8")
        for rel in FILES:
            compile((staged / rel).read_bytes(), str(rel), "exec")
        subprocess.run(["sudo", "-n", "true"], check=True)
        backup = Path(tempfile.mkdtemp(prefix="Attendance_Final_Roster_", dir=backup_root))
        for rel in EXISTING:
            (backup / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / rel, backup / rel)
        print(f"Backup: {backup}", flush=True)

        try:
            for rel in EXISTING:
                replace(staged / rel, ROOT / rel)
            subprocess.run(RESTART, check=True)
            ready()
        except (Exception, KeyboardInterrupt):
            print("Restoring the previous backend files...", flush=True)
            for rel in EXISTING:
                replace(backup / rel, ROOT / rel)
            subprocess.run(RESTART, check=True)
            ready()
            raise
    print("ATTENDANCE FINAL ROSTER FIX INSTALLED")


if __name__ == "__main__":
    try:
        if not all((ROOT / rel).is_file() for rel in EXISTING):
            raise RuntimeError(f"Workforce backend files missing under {ROOT}.")
        (ROOT / "backups").mkdir(exist_ok=True)
        with (ROOT / "backups" / ".early-checkout-install.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            install()
    except (Exception, KeyboardInterrupt) as exc:
        print(f"INSTALLATION STOPPED: {exc}", file=sys.stderr)
        sys.exit(1)
