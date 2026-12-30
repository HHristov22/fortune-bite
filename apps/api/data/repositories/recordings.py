"""Claim and settle leased recording work under row locks."""

import json
import random
from uuid import UUID

from sqlalchemy import Connection, text
from sqlalchemy.orm import Session

from data.audio import formats
from data.audio.jobs import RecordingJob
from data.audio.queue import ready, versions
from data.projections import optional_scalar, project
from domain.policies.recordings import RecordingFailure, retry_decision

WORKABLE = """g.archived_at IS NULL AND e.audio_mode='required'
 AND e.status IN ('preparing','ready','scheduled','open')
 AND (e.ends_at IS NULL OR e.ends_at>clock_timestamp())"""


def provider_delay(db: Session | Connection, key: str) -> int:
    return (
        optional_scalar(
            int,
            db.scalar(
                text("""SELECT ceil(extract(epoch FROM expires_at-clock_timestamp()))::int
                 FROM worker_leases WHERE task=:key AND expires_at>clock_timestamp()"""),
                {"key": key},
            ),
        )
        or 0
    )


def pause_provider(db: Session | Connection, key: str, delay: float) -> None:
    db.execute(
        text("""INSERT INTO worker_leases(task,token,expires_at)
              VALUES (:key,gen_random_uuid(),now()+:delay*interval '1 second')
              ON CONFLICT(task) DO UPDATE SET expires_at=greatest(worker_leases.expires_at,excluded.expires_at)"""),
        {"key": key, "delay": delay},
    )


def claim(db: Session | Connection) -> RecordingJob | None:
    # A built-in may already be cached. Only private jobs always need synthesis.
    job = (
        db.execute(
            text(f"""
        select j.id,j.asset_id,a.event_id,a.fortune_id,j.attempts,j.max_attempts,a.fingerprint
        from jobs j join audio_assets a on a.id=j.asset_id
        join events e on e.id=a.event_id join groups g on g.id=e.group_id
        join fortunes f on f.event_id=e.id and f.id=a.fortune_id
        join jsonb_each_text(cast(:backoffs as jsonb)) quota on quota.key=e.model_revision
        where {WORKABLE}
        and a.status='pending' and ((j.status='queued' and j.run_after<=now())
            or (j.status='running' and j.lease_until<=now()))
        and (f.builtin_id is not null or not exists
             (select from worker_leases where task=quota.value and expires_at>now()))
        order by j.run_after,j.id limit 1 for update of j skip locked
    """),
            {"backoffs": json.dumps(formats.registry.backoffs)},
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
    return project(RecordingJob, {**job, **data, "token": token})


def finish(
    db: Session | Connection,
    job: RecordingJob,
    key: str | None = None,
    ms: int | None = None,
    error: RecordingFailure | None = None,
) -> bool:
    # A provider's quota applies even if the event closed or the lease expired
    # during I/O. Only the job-specific updates below require a current lease.
    retry = None
    if error:
        retry = retry_decision(
            error, job["attempts"], job["max_attempts"], jitter=random.random()
        )
        if retry.shared_backoff:
            adapter = formats.registry.for_revision(job["model_revision"])
            pause_provider(db, adapter.BACKOFF_KEY, retry.delay)
    e = job["event_id"]
    event_status = optional_scalar(
        str,
        db.scalar(
            text(f"""select e.status from events e join groups g on g.id=e.group_id
        where e.id=:event_id and {WORKABLE} for update of e for share of g"""),
            job,
        ),
    )
    if event_status is None:
        return False
    asset = optional_scalar(
        UUID,
        db.scalar(
            text(
                "select id from audio_assets where id=:asset_id and status='pending' for update"
            ),
            job,
        ),
    )
    if not asset or not optional_scalar(
        UUID,
        db.scalar(
            text("""select id from jobs where id=:id and status='running' and
        lease_token=:token and lease_until>clock_timestamp() for update"""),
            job,
        ),
    ):
        return False
    current = next(
        (r for r in versions(db, e, job["fortune_id"]) if r["asset_id"] == asset), None
    )
    if (
        not current
        or not formats.matches_fingerprint(current)
        or current["fingerprint"] != job["fingerprint"]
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
    if retry and error:
        if retry.refund_attempt:
            # claim() caps the increment at max_attempts, so decrementing the
            # stored counter would grant an extra try on a reclaimed last lease.
            db.execute(
                text("""UPDATE jobs SET status='queued',attempts=:attempts,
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
    if event_status == "preparing" and ready(db, e):
        db.execute(
            text(
                "update events set status='ready',version=version+1 where id=:event_id"
            ),
            job,
        )
    return True
