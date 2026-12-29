from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel

from domain.entities.feedback import FeedbackInput
from presentation.dependencies import DB, User

router = APIRouter()


def oversized(request: Request) -> bool:
    """Reject unbounded feedback before FastAPI reads or parses the body."""
    if request.method != "POST" or request.url.path.rstrip("/") != "/api/v1/feedback":
        return False
    size = request.headers.get("content-length", "")
    return (
        not size.isdecimal()
        or len(size) > 5
        or int(size) > 16384
        or "transfer-encoding" in request.headers
    )


class Receipt(BaseModel):
    reference: str


@router.post("/feedback", status_code=202)
def submit(
    data: FeedbackInput,
    user: User,
    db: DB,
    background: BackgroundTasks,
    request: Request,
) -> Receipt:
    reference, key = request.app.state.feedback(db).submit(user, data)
    if key is not None:
        # The request commits before the scheduled wakeup.
        background.add_task(request.app.state.deliver_feedback, key)
    return Receipt(reference=reference)
