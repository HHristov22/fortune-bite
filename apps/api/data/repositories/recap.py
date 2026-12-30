"""One ordered set of public results for the closed table and its midnight mail."""

# A manual close can happen before the deadline. Keep the text archive readable
# then, without disclosing recipients before the promised end of the last day.
RECAP_ROWS = """
WITH visible_draws AS (
    SELECT d.fortune_id, d.drawn_at, d.id AS draw_id,
           CASE WHEN m.status='active' THEN u.first_name || ' ' || u.last_name
                ELSE 'Бивш гост' END AS recipient_name,
           CASE WHEN m.status='active' THEN u.avatar_id END AS avatar_id
    FROM draws d
    JOIN events e ON e.id=d.event_id
    JOIN users u ON u.id=d.user_id
    JOIN memberships m ON m.group_id=d.group_id AND m.user_id=d.user_id
    WHERE d.event_id=:event AND e.ends_at<=clock_timestamp()
      AND d.hidden_at IS NULL AND u.disabled_at IS NULL
), results AS (
    SELECT f.display_text, a.first_name || ' ' || a.last_name AS author_name,
           CASE WHEN f.builtin_id IS NULL THEN 'manual' ELSE 'builtin' END AS source,
           d.recipient_name,d.avatar_id,d.drawn_at,d.draw_id,f.id AS fortune_id
    FROM fortunes f
    LEFT JOIN memberships writer ON writer.group_id=f.group_id
        AND writer.user_id=f.author_id AND writer.status='active'
    LEFT JOIN users a ON a.id=writer.user_id AND a.disabled_at IS NULL
    LEFT JOIN visible_draws d ON d.fortune_id=f.id
    WHERE f.event_id=:event
)
"""
RECAP_ORDER = " ORDER BY drawn_at NULLS LAST,draw_id,fortune_id"
