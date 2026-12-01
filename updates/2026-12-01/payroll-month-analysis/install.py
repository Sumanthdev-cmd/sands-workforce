"""Install read-only payroll analysis and a dedicated PDF section."""
import fcntl,json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
from urllib.request import urlopen
from integrate import integrate_service,integrate_pdf
ROOT=Path('/home/ubuntu/sands-workforce')
SERVICE=Path('backend/app/services/financial_records.py')
PDF=SERVICE.with_name('financial_pdf.py')
NEW=SERVICE.with_name('payroll_month_analysis.py')
RESTART=['sudo','-n','systemctl','restart','sands-backend']
def ready():
    for _ in range(20):
        try:
            with urlopen('http://127.0.0.1:8000/api/v1/health/ready',timeout=3) as r:
                if json.load(r).get('status')=='ready':return
        except (OSError,ValueError):pass
        time.sleep(2)
    raise RuntimeError('Backend readiness check failed.')
def atomic(data,path):
    fd,tmp=tempfile.mkstemp(prefix='.payroll-analysis-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data)
        os.chmod(tmp,path.stat().st_mode & 0o777 if path.exists() else 0o644);os.replace(tmp,path)
    finally:Path(tmp).unlink(missing_ok=True)
def install():
    source={SERVICE:integrate_service((ROOT/SERVICE).read_text(encoding='utf-8')).encode(),PDF:integrate_pdf((ROOT/PDF).read_text(encoding='utf-8')).encode(),NEW:Path(__file__).with_name(NEW.name).read_bytes()}
    if (ROOT/NEW).exists() and (ROOT/NEW).read_bytes()!=source[NEW]:raise RuntimeError('An existing payroll analysis module differs. No files changed.')
    for rel,data in source.items():compile(data,str(rel),'exec')
    subprocess.run(['sudo','-n','true'],check=True)
    backup=Path(tempfile.mkdtemp(prefix='Payroll_Month_Analysis_',dir=ROOT/'backups'))
    for rel in source:
        if (ROOT/rel).exists():shutil.copy2(ROOT/rel,backup/rel.name)
    print('Backup: '+str(backup),flush=True)
    try:
        for rel in (NEW,SERVICE,PDF):atomic(source[rel],ROOT/rel)
        subprocess.run(RESTART,check=True);ready()
    except (Exception,KeyboardInterrupt):
        for rel in source:
            if (backup/rel.name).exists():atomic((backup/rel.name).read_bytes(),ROOT/rel)
            else:(ROOT/rel).unlink(missing_ok=True)
        subprocess.run(RESTART,check=True);ready();raise
    print('PAYROLL MONTH ANALYSIS UPDATE INSTALLED',flush=True)
    print('Financial Records > Payroll runs > Download a NEW PDF. The comparison starts on a new page at the end.',flush=True)
if __name__=='__main__':
    try:
        (ROOT/'backups').mkdir(exist_ok=True)
        with (ROOT/'backups/.payroll-analysis-install.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);install()
    except (Exception,KeyboardInterrupt) as e:print('INSTALLATION STOPPED: '+str(e),file=sys.stderr);sys.exit(1)
