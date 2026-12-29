"""Claim and settle leased recording work under row locks."""

import random

from sqlalchemy import text

from data.audio import formats
from data.audio.queue import ready, versions
from domain.policies.recordings import retry_decision

WORKABLE = """g.archived_at IS NULL AND e.audio_mode='required'
 AND e.status IN ('preparing','ready','scheduled','open')
 AND (e.ends_at IS NULL OR e.ends_at>clock_timestamp())"""


def claim(db):
    job = (
        db.execute(
            text(f"""
        select j.id,j.asset_id,a.event_id,a.fortune_id,j.attempts,j.max_attempts,a.fingerprint
        from jobs j join audio_assets a on a.id=j.asset_id
        join events e on e.id=a.event_id join groups g on g.id=e.group_id
        where {WORKABLE} and e.model_revision=ANY(CAST(:revisions AS text[]))
        and a.status='pending' and ((j.status='queued' and j.run_after<=now())
            or (j.status='running' and j.lease_until<=now()))
        and not exists (select from worker_leases where task='glaslab-backoff' and expires_at>now())
        order by j.run_after,j.id limit 1 for update of j skip locked
    """),
            {"revisions": list(formats.registry.revisions)},
        )
        .mappings()
        .first()
    )
    if not job:
        return None
    token = db.scalar(
        text("""
        update jobs set attempts=least(attempts+1,max_attempts),status='running',lease_token=gen_random_uuid(),
        lease_until=clock_timestamp()+interval '120 seconds',updated_at=now() where id=:id returning lease_token
    """),
        {"id": job.id},
    )
    data = (
        db.execute(
            text("""select f.builtin_id,e.voice_id,1.00 AS speed,1.00 AS melody,e.model_revision,coalesce(f.spoken_text,f.display_text) AS spoken_text,f.content_version
        from events e join fortunes f on e.id=f.event_id where e.id=:e and f.id=:f"""),
            {"e": job.event_id, "f": job.fortune_id},
        )
        .mappings()
        .one()
    )
    return dict(job, **data, token=token)


def finish(db, job, key=None, ms=None, error=None):
    e = job["event_id"]
    event = db.execute(
        text(f"""select e.id,e.status from events e join groups g on g.id=e.group_id
        where e.id=:event_id and {WORKABLE} for update of e for share of g"""),
        job,
    ).first()
    if not event:
        return False
    asset = db.scalar(
        text(
            "select id from audio_assets where id=:asset_id and status='pending' for update"
        ),
        job,
    )
    if not asset or not db.scalar(
        text("""select id from jobs where id=:id and status='running' and
        lease_token=:token and lease_until>clock_timestamp() for update"""),
        job,
    ):
        return False
    current = next(
        (r for r in versions(db, e, job["fortune_id"]) if r.asset_id == asset), None
    )
    if (
        not current
        or not formats.matches_fingerprint(current)
        or current.fingerprint != job["fingerprint"]
    ):
        db.execute(
            text("update audio_assets set status='obsolete' where id=:asset_id"), job
        )
        db.execute(
            text(
                "update jobs set status='cancelled',lease_token=null,lease_until=null,updated_at=now() where id=:id"
            ),
            job,
        )
        return False
    if error:
        retry = retry_decision(
            error, job["attempts"], job["max_attempts"], jitter=random.random()
        )
        if retry.refund_attempt:
            db.execute(
                text("""UPDATE jobs SET status='queued',attempts=attempts-1,
                      run_after=now()+:delay*interval '1 second',lease_token=null,
                      lease_until=null,updated_at=now() WHERE id=:id"""),
                dict(job, delay=retry.delay),
            )
            return False
        db.execute(
            text("""update jobs set status=:state,run_after=now()+:delay*interval '1 second',
            last_error_code=:code,lease_token=null,lease_until=null,updated_at=now() where id=:id"""),
            dict(
                job,
                state="failed" if retry.failed else "queued",
                delay=retry.delay,
                code=error.code,
            ),
        )
        if retry.shared_backoff:
            # Other instances and later ticks must respect the same Retry-After.
            db.execute(
                text("""
              INSERT INTO worker_leases(task,token,expires_at)
              VALUES ('glaslab-backoff',gen_random_uuid(),now()+:delay*interval '1 second')
              ON CONFLICT(task) DO UPDATE SET expires_at=greatest(worker_leases.expires_at,excluded.expires_at)
            """),
                dict(delay=retry.delay),
            )
        if retry.failed:
            db.execute(
                text("update audio_assets set status='failed' where id=:asset_id"), job
            )
        return False
    db.execute(
        text("""update audio_assets set status='ready',object_key=:key,duration_ms=:ms
        where id=:asset_id"""),
        dict(job, key=key, ms=ms),
    )
    db.execute(
        text("""update jobs set status='succeeded',lease_token=null,lease_until=null,
        last_error_code=null,updated_at=now() where id=:id"""),
        job,
    )
    if event.status == "preparing" and ready(db, e):
        db.execute(
            text(
                "update events set status='ready',version=version+1 where id=:event_id"
            ),
            job,
        )
    return True
