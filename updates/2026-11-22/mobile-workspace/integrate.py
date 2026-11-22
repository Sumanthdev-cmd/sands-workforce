from pathlib import Path
import hashlib
IMPORT='import "./mobile-design.css";\n'
def integrate(source):
 start=source.index('function Dashboard()');end=source.index('\n}',start)+2
 chunk=source[start:end]
 if 'mobile-design-dashboard' in chunk:
  if IMPORT not in source:raise RuntimeError('Dashboard style import missing')
  return source
 if hashlib.sha256(chunk.encode()).hexdigest()!=Path(__file__).with_name('dashboard.sha256').read_text().strip():raise RuntimeError('Dashboard changed since reviewed version. Send current frontend/src/App.jsx; nothing changed.')
 updated=chunk.replace('className="page"','className="page mobile-design-dashboard"',1)
 return IMPORT+source[:start]+updated+source[end:]
