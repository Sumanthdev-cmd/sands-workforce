GUARD='''
# attendance-final-current-roster-v1
_grid_before_current_roster = grid

def grid(db, user, start, end):
    result = _grid_before_current_roster(db, user, start, end)
    # Filter the final result, including rows added by historical projections.
    today = datetime.now(ZoneInfo(user.organization.timezone or 'Asia/Kolkata')).date()
    active = db.execute(text("""
        SELECT e.id, u.employee_code
        FROM employees e JOIN users u ON u.id=e.user_id AND u.organization_id=e.organization_id
        WHERE e.organization_id=:org AND u.is_active=true AND e.employment_status='ACTIVE'
          AND (e.last_working_day IS NULL OR e.last_working_day>=:today)
          AND NOT EXISTS (SELECT 1 FROM workforce_catalogue_state cs
              WHERE cs.organization_id=e.organization_id AND cs.person_id=e.id
                AND cs.kind='employee' AND cs.archived_at IS NOT NULL)
    """), dict(org=user.organization_id, today=today)).mappings().all()
    allowed_ids = {str(r['id']) for r in active}
    allowed_codes = {r['employee_code'] for r in active}
    result = dict(result)
    result['rows'] = [r for r in result.get('rows', [])
        if str(r.get('kind', '')).lower() != 'employee'
        or (str(r.get('id', '')) in allowed_ids and r.get('code') in allowed_codes)]
    return result
'''
def integrate(s):
    if '# attendance-final-current-roster-v1' in s:
        if s.endswith(GUARD):return s
        raise RuntimeError('Final roster guard changed. No files changed.')
    if 'def grid(db' not in s or 'def calendar_cell(' not in s:
        raise RuntimeError('Unrecognised attendance grid. No files changed.')
    return s.rstrip()+'\n'+GUARD
