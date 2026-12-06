"""Current membership + append-only history, inside the caller's write transaction."""
from datetime import datetime, timedelta, timezone


def set_membership(con, organization_id, user_id, role, status, actor_id, *,
                   membership_application_id=None, organization_application_id=None, legacy_request_id=None, at=None):
    if not con.in_transaction:
        raise ValueError('成員異動必須在寫入交易內執行')
    if role not in ('Member', 'Manager') or status not in ('Active', 'Left', 'Removed'):
        raise ValueError('不合法的成員角色或狀態')
    old = con.execute('SELECT member_role,status FROM organization_member WHERE organization_id=? AND user_id=?',
                      (organization_id, user_id)).fetchone()
    if old and tuple(old) == (role, status):
        return False
    if not old and status != 'Active':
        return False
    if old and status != 'Active' and role != old[0]:
        raise ValueError('離開或移除時不可同時變更角色')
    if not old:
        kind = 'Joined'
    elif old[1] != 'Active' and status == 'Active':
        kind = 'Rejoined'
    elif status == 'Active':
        kind = 'Promoted' if role == 'Manager' else 'Demoted'
    else:
        kind = status
    if at is None:
        at = datetime.now(timezone(timedelta(hours=8))).replace(tzinfo=None).isoformat(timespec='seconds')
    # A savepoint keeps the pair atomic even if a caller catches an IntegrityError.
    con.execute('SAVEPOINT membership_change')
    try:
        con.execute('''INSERT INTO organization_member(organization_id,user_id,member_role,joined_at,status)
            VALUES(?,?,?,?,?) ON CONFLICT(organization_id,user_id) DO UPDATE
            SET member_role=excluded.member_role,status=excluded.status''', (organization_id,user_id,role,at,status))
        con.execute('''INSERT INTO membership_history(organization_id,user_id,from_role,to_role,from_status,to_status,
            change_type,changed_at,actor_id,membership_application_id,organization_application_id,legacy_request_id)
            VALUES(?,?,?,?,?,?,?,?,?,?,?,?)''',
            (organization_id,user_id,old[0] if old else None,role,old[1] if old else None,status,kind,at,actor_id,
             membership_application_id,organization_application_id,legacy_request_id))
        con.execute('RELEASE membership_change')
    except Exception:
        con.execute('ROLLBACK TO membership_change')
        con.execute('RELEASE membership_change')
        raise
    return True
