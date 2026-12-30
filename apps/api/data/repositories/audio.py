from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from data.audio import queue, storage
from data.database.runtime import consume_limit
from data.projections import optional_scalar, project_many, project_optional, scalar
from domain.entities.recordings import AudioAccess, RecordingVersion, VoiceInfo


class PostgresAudioRepository:
    def __init__(self, db: Session):
        self.db = db

    def voices(self) -> Sequence[VoiceInfo]:
        rows = self.db.execute(
            text("select id,label from voices where active order by id")
        )
        return project_many(VoiceInfo, rows.mappings())

    def active(self, v: str) -> bool | None:
        return optional_scalar(
            bool,
            self.db.scalar(text("select active from voices where id=:v"), {"v": v}),
        )

    def now(self) -> datetime:
        return scalar(datetime, self.db.scalar(text("select clock_timestamp()")))

    def versions(self, e: UUID, f: UUID | None = None) -> Sequence[RecordingVersion]:
        return queue.versions(self.db, e, f)

    def reset(self, asset_id: UUID) -> None:
        queue.reset(self.db, asset_id)

    def schedule(self, u: UUID) -> None:
        consume_limit(self.db, "audio-kick:" + str(u), 30, 60)
        queue.mark_queued(self.db)

    def member(self, e: UUID, u: UUID, lock: bool) -> AudioAccess | None:
        row = (
            self.db.execute(
                text(
                    """select e.version,e.status,e.ends_at,m.role from events e join memberships m on m.group_id=e.group_id
            join groups g on g.id=e.group_id where e.id=:e and m.user_id=:u and m.status='active'
            and g.archived_at is null
            and e.status<>'closed' and (e.ends_at IS NULL OR e.ends_at>clock_timestamp())"""
                    + (" for update of e" if lock else "")
                ),
                {"e": e, "u": u},
            )
            .mappings()
            .first()
        )
        return project_optional(AudioAccess, row)

    def repair(self, e: UUID, row: RecordingVersion) -> bool:
        asset = row["asset_id"]
        if asset is None or not optional_scalar(
            UUID,
            self.db.scalar(
                text("""select id from events where id=:e and status<>'closed'
                and (ends_at is null or ends_at>clock_timestamp()) for update"""),
                {"e": e},
            ),
        ):
            return False
        if optional_scalar(
            UUID,
            self.db.scalar(
                text(
                    "select id from audio_assets where id=:a and status='ready' and object_key=:k for update"
                ),
                {"a": asset, "k": row["object_key"]},
            ),
        ):
            key = row["object_key"]
            if key and storage.CATALOG.fullmatch(key):
                # Stop offering this exact missing file to new tables during repair.
                self.db.execute(
                    text("""UPDATE builtin_recordings
                        SET object_key=NULL,duration_ms=NULL,run_after=now(),attempts=0
                        WHERE object_key=:key"""),
                    {"key": storage.media_key(key)},
                )
            queue.reset(self.db, asset)
            self.db.execute(
                text(
                    "update events set status='preparing',version=version+1 where id=:e and status='ready'"
                ),
                {"e": e},
            )
            return True
        return False

    def available(self, e: UUID) -> bool | None:
        return optional_scalar(
            bool,
            self.db.scalar(
                text("""select true from events where id=:e and status<>'closed'
                and (ends_at is null or ends_at>clock_timestamp())"""),
                {"e": e},
            ),
        )

    def authored(self, e: UUID, f: UUID, u: UUID) -> bool | None:
        return optional_scalar(
            bool,
            self.db.scalar(
                text(
                    "select true from fortunes where event_id=:e and id=:f and author_id=:u"
                ),
                {"e": e, "f": f, "u": u},
            ),
        )

    def received(self, e: UUID, u: UUID, draw_id: UUID | None) -> UUID | None:
        return optional_scalar(
            UUID,
            self.db.scalar(
                text("""
        select d.fortune_id from draws d join events e on e.id=d.event_id
        join memberships m on m.group_id=e.group_id and m.user_id=d.user_id
        join groups g on g.id=e.group_id
        where d.event_id=:e and d.hidden_at is null and d.user_id=:u and m.status='active' and g.archived_at is null
          and (cast(:draw_id as uuid) is null or d.id=:draw_id)
          and e.audio_mode='required' and e.status in ('open','scheduled') and e.ends_at>clock_timestamp()
        order by d.drawn_at desc, d.id desc limit 1
    """),
                {"e": e, "u": u, "draw_id": draw_id},
            ),
        )
