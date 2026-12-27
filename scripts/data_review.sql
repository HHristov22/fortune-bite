-- Run as one read-only query on schema 0022. Return counts only.
WITH owners AS (
    SELECT g.id, g.archived_at,
           count(*) FILTER (WHERE m.role='owner' AND u.disabled_at IS NULL) AS owners,
           count(u.id) FILTER (WHERE u.disabled_at IS NULL) AS members
    FROM groups g LEFT JOIN memberships m ON m.group_id=g.id AND m.status='active'
    LEFT JOIN users u ON u.id=m.user_id
    GROUP BY g.id
), sizes AS (
    SELECT e.id, e.target_count, count(f.id) AS n
    FROM events e LEFT JOIN fortunes f ON f.event_id=e.id GROUP BY e.id
)
SELECT 'invalid_active_owner_count' AS metric, count(*) AS total FROM owners
WHERE owners<>1 AND (archived_at IS NULL OR members>0)
UNION ALL SELECT 'mismatched_table_names', count(*) FROM groups g JOIN events e ON e.group_id=g.id
WHERE NOT e.legacy_extra AND e.title<>g.name AND e.status<>'closed'
  AND (e.ends_at IS NULL OR e.ends_at>now())
  AND NOT EXISTS (SELECT FROM events x WHERE x.group_id=g.id AND x.legacy_extra)
UNION ALL SELECT 'empty_archives', count(*) FROM owners WHERE archived_at IS NOT NULL AND members=0
UNION ALL SELECT 'invalid_active_members', count(*) FROM memberships m JOIN users u ON u.id=m.user_id
WHERE m.status='active' AND u.disabled_at IS NOT NULL
UNION ALL SELECT 'stale_proposals', count(*) FROM fortune_proposals w
JOIN memberships m ON m.group_id=w.group_id AND m.user_id=w.user_id
WHERE m.status<>'active'
UNION ALL SELECT 'wrong_capacity', count(*) FROM sizes WHERE n>200 OR target_count<>greatest(1,n)
UNION ALL SELECT 'missing_or_mismatched_copies', count(*) FROM draws d
JOIN users u ON u.id=d.user_id JOIN fortunes f ON f.id=d.fortune_id
LEFT JOIN personal_fortunes p ON p.draw_id=d.id
WHERE d.hidden_at IS NULL AND u.disabled_at IS NULL
AND (p.draw_id IS NULL OR p.recipient_id<>d.user_id OR p.event_id<>d.event_id
     OR p.fortune_id IS DISTINCT FROM f.id OR p.drawn_at<>d.drawn_at)
UNION ALL SELECT 'unexpected_retained_copies', count(*) FROM personal_fortunes p
JOIN users u ON u.id=p.recipient_id LEFT JOIN users a ON a.id=p.author_id
LEFT JOIN draws d ON d.id=p.draw_id
WHERE u.disabled_at IS NOT NULL OR a.disabled_at IS NOT NULL OR d.hidden_at IS NOT NULL
UNION ALL SELECT 'active_sessions_for_disabled_users', count(*) FROM sessions s JOIN users u ON u.id=s.user_id
WHERE u.disabled_at IS NOT NULL AND s.revoked_at IS NULL AND s.expires_at>now()
UNION ALL SELECT 'expired_unpublished', count(*) FROM events
WHERE status IN ('draft','collecting','preparing','ready') AND ends_at<=now()
UNION ALL SELECT 'unpublished_over_90_days', count(*) FROM events
WHERE status IN ('draft','collecting','preparing','ready') AND created_at<now()-interval '90 days'
UNION ALL SELECT 'past_purge_deadline', count(*) FROM events
WHERE status IN ('scheduled','open','closed') AND coalesce(purge_after,ends_at+interval '2160 hours')<=now()
UNION ALL SELECT 'expired_audio', count(*) FROM audio_assets a JOIN events e ON e.id=a.event_id
WHERE e.status='closed' OR e.ends_at<=now()
UNION ALL SELECT 'failed_jobs', count(*) FROM jobs WHERE status='failed'
UNION ALL SELECT 'objects_waiting_over_24h', count(*) FROM retired_objects WHERE queued_at<now()-interval '24 hours'
UNION ALL SELECT 'partial_maintenance_failure', count(*) FROM maintenance_runs
WHERE task='daily' AND summary->'failed'<>'[]'::jsonb
UNION ALL SELECT 'missing_or_stale_maintenance', count(*) FROM (SELECT 1) v
WHERE NOT EXISTS (SELECT FROM maintenance_runs WHERE task='daily' AND completed_at>now()-interval '36 hours')
ORDER BY metric;
