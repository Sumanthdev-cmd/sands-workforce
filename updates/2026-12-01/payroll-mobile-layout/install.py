"""Install mobile payroll layout in the production frontend."""
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from integrate import integrate

ROOT = Path("/home/ubuntu/sands-workforce")
CURRENT = Path("/srv/sands-workforce/current")
BUILDER = ROOT.parent / "sands_production_frontend.py"
PAYLOAD = Path(__file__).resolve().with_name("payload")
APP = Path("frontend/src/PayrollWorkspace.jsx")
COMPONENTS = [APP.with_name(x.name) for x in PAYLOAD.iterdir()]


def run(args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def install():
    if not BUILDER.is_file() or not CURRENT.is_symlink() or not CURRENT.resolve().is_dir():
        raise RuntimeError("Production website builder or current release is missing.")
    old_release = CURRENT.resolve()
    with tempfile.TemporaryDirectory(prefix="sands-issue-") as directory:
        staged = Path(directory)
        (staged / APP).parent.mkdir(parents=True)
        original = (ROOT / APP).read_text(encoding="utf-8")
        updated = integrate(original)
        (staged / APP).write_text(updated, encoding="utf-8")
        for rel in COMPONENTS:
            (staged / rel).write_bytes((PAYLOAD / rel.name).read_bytes())
        run(["sudo", "-n", "true"])
        backup = Path(tempfile.mkdtemp(prefix="Payroll_Mobile_Layout_", dir=ROOT / "backups"))
        shutil.copy2(ROOT / APP, backup / APP.name)
        for rel in COMPONENTS:
            if (ROOT / rel).exists():shutil.copy2(ROOT / rel, backup / rel.name)
        (backup / "previous-release.txt").write_text(str(old_release) + "\n")
        print(f"Backup: {backup}", flush=True)
        try:
            for rel in (*COMPONENTS, APP):
                target = ROOT / rel
                temp = target.with_name(target.name + ".issue-new")
                shutil.copy2(staged / rel, temp)
                os.replace(temp, target)
            run(["python3", "-u", BUILDER], cwd=ROOT)
        except (Exception, KeyboardInterrupt):
            shutil.copy2(backup / APP.name, ROOT / APP)
            for rel in COMPONENTS:
                if (backup / rel.name).exists():shutil.copy2(backup / rel.name, ROOT / rel)
                else:(ROOT / rel).unlink(missing_ok=True)
            if CURRENT.resolve() != old_release:
                temporary_link = CURRENT.with_name("current.issue-rollback")
                run(["sudo", "-n", "ln", "-sfn", old_release, temporary_link])
                run(["sudo", "-n", "mv", "-Tf", temporary_link, CURRENT])
                run(["sudo", "-n", "systemctl", "reload", "caddy"])
            raise
    print("PAYROLL MOBILE LAYOUT FIX INSTALLED")


if __name__ == "__main__":
    try:
        (ROOT / "backups").mkdir(exist_ok=True)
        with (ROOT / "backups" / ".evidence-install.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            install()
    except (Exception, KeyboardInterrupt) as exc:
        print(f"INSTALLATION STOPPED: {exc}", file=sys.stderr)
        sys.exit(1)
