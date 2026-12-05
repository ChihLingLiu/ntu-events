-- The API authorizes the current actor. The database checks organization eligibility.
DROP TRIGGER IF EXISTS event_publish;
CREATE TRIGGER event_publish BEFORE UPDATE ON event
WHEN NEW.status='Published' BEGIN
    SELECT RAISE(ABORT,'已發布活動至少需要一個啟用中的分類') WHERE NOT EXISTS (
        SELECT 1 FROM event_category ec JOIN category c USING(category_id)
        WHERE ec.event_id=NEW.event_id AND c.is_active=1);
    SELECT RAISE(ABORT,'組織目前無法發布或維持已發布活動')
        WHERE NEW.organization_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM organization o
        JOIN organization_member m USING(organization_id)
        JOIN user_account u USING(user_id)
        WHERE o.organization_id=NEW.organization_id
          AND (o.status='Approved' OR (o.status='Closing' AND OLD.status='Published'
               AND OLD.organization_id=NEW.organization_id))
          AND m.member_role='Manager' AND m.status='Active' AND u.account_status='Active');
END;
