"""A catalog warmup has no event, asset or lease. A queue job has all three."""

from typing import TypeGuard
from uuid import UUID

from domain.entities.recordings import Reading, RecordingIdentity


class CatalogReading(Reading):
    builtin_id: UUID


class RecordingJob(RecordingIdentity):
    id: UUID
    token: UUID
    asset_id: UUID
    attempts: int
    max_attempts: int
    builtin_id: UUID | None
    fingerprint: str


type SynthesisRequest = CatalogReading | RecordingJob


def is_leased(row: SynthesisRequest) -> TypeGuard[RecordingJob]:
    return "fingerprint" in row
