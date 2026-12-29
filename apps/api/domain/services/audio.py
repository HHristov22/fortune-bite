from collections.abc import Callable
from functools import partial
from uuid import UUID

from domain.entities.recordings import AudioAccess, RecordingVersion
from domain.errors import ErrorKind, fail
from domain.interfaces.audio import AudioRepository, RecordingReader
from domain.interfaces.transactions import UnitOfWork

type Playback = tuple[str, Callable[[], None]]
type PreparationItem = tuple[UUID, str, str | None, bool]


class AudioService:
    def __init__(
        self,
        repo: AudioRepository,
        recordings: RecordingReader,
        work: UnitOfWork,
        matches_fingerprint: Callable[[RecordingVersion], bool],
    ):
        self.matches_fingerprint = matches_fingerprint
        self.work = work
        self.recordings = recordings
        self.repo = repo

    def voices(self) -> list[tuple[str, str, bool]]:
        voices = self.repo.voices()
        samples = self.recordings.samples()
        return [
            (row["id"], row["label"], self.recordings.sample_key(row["id"]) in samples)
            for row in voices
        ]

    def sample(self, v: str) -> str:
        if not self.repo.active(v):
            fail(
                ErrorKind.NOT_FOUND,
                "voice_missing",
                "Този глас вече не е в списъка. Избери друг.",
            )

        return self.recordings.sample_key(v)

    def member(self, e: UUID, u: UUID, lock: bool = False) -> AudioAccess:
        row = self.repo.member(e, u, lock)
        if not row:
            fail(ErrorKind.NOT_FOUND, "event_missing", "Тази баница не е достъпна.")
        if lock and (
            row["status"] == "closed"
            or (row["ends_at"] and row["ends_at"] <= self.repo.now())
        ):
            fail(ErrorKind.CONFLICT, "invalid_state", "Баницата вече е прибрана.")
        return row

    def schedule(self, e: UUID, u: UUID) -> None:
        self.member(e, u, lock=True)
        self.repo.schedule(u)

    def preparation(
        self, e: UUID, u: UUID
    ) -> tuple[AudioAccess, list[PreparationItem]]:
        event = self.member(e, u)
        items: list[PreparationItem] = []
        for row in self.repo.versions(e):
            status = (
                row["status"]
                if row["status"] and self.matches_fingerprint(row)
                else "missing"
            )
            preview = status == "ready" and (
                event["role"] == "owner" or row["author_id"] == u
            )
            items.append((row["fortune_id"], status, row["last_error_code"], preview))
        return event, items

    def retry(self, e: UUID, f: UUID, u: UUID) -> None:
        event = self.member(e, u, lock=True)
        for r in self.repo.versions(e):
            if (
                event["status"] in ("preparing", "ready", "scheduled", "open")
                and r["fortune_id"] == f
                and r["status"] == "failed"
                and r["asset_id"] is not None
                and self.matches_fingerprint(r)
            ):
                self.repo.reset(r["asset_id"])
                return
        fail(
            ErrorKind.CONFLICT,
            "stale_job",
            "Състоянието на записа се промени. Обнови страницата.",
        )

    def preview(self, e: UUID, f: UUID, u: UUID) -> Playback:
        event = self.member(e, u)
        if event["role"] != "owner" and not self.repo.authored(e, f, u):
            fail(ErrorKind.NOT_FOUND, "audio_missing", "Няма такъв запис.")
        return self.playback(e, f)

    def mine(self, e: UUID, u: UUID, draw_id: UUID | None) -> Playback:
        f = self.repo.received(e, u, draw_id)
        if not f:
            fail(ErrorKind.NOT_FOUND, "audio_missing", "Няма такъв запис.")
        return self.playback(e, f)

    def _repair(self, e: UUID, row: RecordingVersion) -> None:
        # The replacement must survive the 503 response to this playback request.
        if self.repo.repair(e, row):
            self.work.commit()

    def playback(self, e: UUID, f: UUID) -> Playback:
        for row in self.repo.versions(e, f):
            if (
                row["fortune_id"] == f
                and row["status"] == "ready"
                and row["object_key"] is not None
                and self.matches_fingerprint(row)
            ):
                if not self.repo.available(e):
                    fail(ErrorKind.NOT_FOUND, "audio_missing", "Няма такъв запис.")
                return row["object_key"], partial(self._repair, e, row)
        fail(ErrorKind.NOT_FOUND, "audio_missing", "Няма готов запис.")
