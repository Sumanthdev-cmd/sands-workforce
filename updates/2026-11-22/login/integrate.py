import hashlib
from pathlib import Path
IMPORT='import WorkforceLogin from "./WorkforceLogin";\n'
def integrate(source):
    start=source.index('function Login()')
    end=source.index('\n',start)
    original=source[start:end]
    replacement='function Login(){return <WorkforceLogin/>}'
    if original==replacement:
        if IMPORT not in source:raise RuntimeError('Login import is missing.')
        return source
    expected=Path(__file__).with_name('login.sha256').read_text().strip()
    if hashlib.sha256(original.encode()).hexdigest()!=expected:
        raise RuntimeError('Login has changed since the reviewed version. No files changed. Send the current frontend/src/App.jsx for compatibility review.')
    return IMPORT+source[:start]+replacement+source[end:]
