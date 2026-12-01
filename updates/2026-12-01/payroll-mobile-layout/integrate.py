"""Add a scoped payroll layout fix without replacing the existing payroll component."""
IMPORT = 'import "./payroll_mobile_layout.css";'
OLD = '<div className="table-wrap">'
NEW = '<div className="table-wrap" tabIndex={0} role="region" aria-label="Payroll table; scroll horizontally to see all columns">'
HINT = '<span className="payroll-table-hint">Swipe the table left or right to see all details and actions.</span>'
DESCRIPTION = 'Finalized payslips available for the signed-in employee.'

def integrate(source):
    if 'payroll-workspace' not in source or 'My Payslips' not in source:
        raise RuntimeError('Expected PayrollWorkspace component was not found; source left unchanged.')
    if OLD not in source and NEW not in source:
        raise RuntimeError('Expected payroll table wrappers were not found; source left unchanged.')
    result = source if IMPORT in source else IMPORT + '\n' + source
    result = result.replace(OLD, NEW)
    if HINT not in result:
        if DESCRIPTION not in result:
            raise RuntimeError('Payslip description anchor was not found; source left unchanged.')
        result = result.replace(DESCRIPTION, DESCRIPTION + HINT, 1)
    return result
