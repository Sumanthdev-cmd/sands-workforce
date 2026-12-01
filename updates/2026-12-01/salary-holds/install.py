"""Back up and install the read-only salary hold financial projection."""
import fcntl,json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
from urllib.request import urlopen
from integrate import integrate
ROOT=Path('/home/ubuntu/sands-workforce')
OLD=Path('backend/app/services/financial_records.py')
NEW=OLD.with_name('financial_salary_holds.py')
RESTART=['sudo','-n','systemctl','restart','sands-backend']
def ready():
    for _ in range(20):
        try:
            with urlopen('http://127.0.0.1:8000/api/v1/health/ready',timeout=3) as r:
                if json.load(r).get('status')=='ready':return
        except (OSError,ValueError):pass
        time.sleep(2)
    raise RuntimeError('Backend readiness check failed.')
def atomic(data,target):
    fd,path=tempfile.mkstemp(prefix='.hold-records-',dir=target.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data)
        os.chmod(path,target.stat().st_mode & 0o777 if target.exists() else 0o644)
        os.replace(path,target)
    finally:Path(path).unlink(missing_ok=True)
def install():
    source=(ROOT/OLD).read_text(encoding='utf-8');updated=integrate(source).encode()
    helper=Path(__file__).with_name(NEW.name).read_bytes()
    if (ROOT/NEW).exists() and (ROOT/NEW).read_bytes()!=helper:
        raise RuntimeError('Existing salary-hold projection differs. No files changed.')
    compile(updated,str(OLD),'exec');compile(helper,str(NEW),'exec')
    subprocess.run(['sudo','-n','true'],check=True)
    backup=Path(tempfile.mkdtemp(prefix='Financial_Salary_Holds_',dir=ROOT/'backups'))
    existed=(ROOT/NEW).exists()
    shutil.copy2(ROOT/OLD,backup/OLD.name)
    if existed:shutil.copy2(ROOT/NEW,backup/NEW.name)
    print('Backup: '+str(backup),flush=True)
    try:
        atomic(helper,ROOT/NEW);atomic(updated,ROOT/OLD)
        subprocess.run(RESTART,check=True);ready()
    except (Exception,KeyboardInterrupt):
        atomic((backup/OLD.name).read_bytes(),ROOT/OLD)
        if existed:atomic((backup/NEW.name).read_bytes(),ROOT/NEW)
        else:(ROOT/NEW).unlink(missing_ok=True)
        subprocess.run(RESTART,check=True);ready();raise
    print('FINANCIAL SALARY HOLDS FIX INSTALLED',flush=True)
    print('Refresh Financial Records, choose Salary holds and select October. No payroll recalculation is required.',flush=True)
if __name__=='__main__':
    try:
        (ROOT/'backups').mkdir(exist_ok=True)
        with (ROOT/'backups/.financial-holds-install.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);install()
    except (Exception,KeyboardInterrupt) as e:
        print('INSTALLATION STOPPED: '+str(e),file=sys.stderr);sys.exit(1)
