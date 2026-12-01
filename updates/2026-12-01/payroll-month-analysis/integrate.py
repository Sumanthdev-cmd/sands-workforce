HOOK='''
# payroll-month-analysis-v1
from app.services import payroll_month_analysis as _payroll_month_analysis
import sys as _payroll_analysis_sys
_before_payroll_analysis_export = export_data

def export_data(db,user,kind,record_id):
    data=_before_payroll_analysis_export(db,user,kind,record_id)
    if kind=='payroll':
        data=dict(data)
        data['sections']=list(data['sections'])+_payroll_month_analysis.comparison(_payroll_analysis_sys.modules[__name__],db,user,record_id)
    return data
'''
def integrate_service(s):
    if '# payroll-month-analysis-v1' in s:
        if s.endswith(HOOK):return s
        raise RuntimeError('Payroll analysis hook differs. No files changed.')
    if 'def export_data(' not in s:raise RuntimeError('Financial Records export not recognised.')
    return s.rstrip()+'\n'+HOOK

def integrate_pdf(s):
    if '# payroll-analysis-page-v1' in s:return s
    anchor="        story.append(p(title,'ExportHeading'))"
    if s.count(anchor)!=1:raise RuntimeError('PDF layout differs. No files changed.')
    s=s.replace('from reportlab.platypus import ', 'from reportlab.platypus import PageBreak, ',1)
    return s.replace(anchor,"        # payroll-analysis-page-v1\n        if title=='Payroll month comparison':story.append(PageBreak())\n"+anchor,1)
