from fastapi import APIRouter, BackgroundTasks, Request

from domain.services.feedback import FeedbackService
from presentation.dependencies import DB, User
from presentation.schemas.feedback import FeedbackInput, Receipt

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


@router.post("/feedback", status_code=202)
def submit(
    data: FeedbackInput,
    user: User,
    db: DB,
    background: BackgroundTasks,
    request: Request,
) -> Receipt:
    service: FeedbackService = request.app.state.feedback(db)
    reference, key = service.submit(user, data.to_domain())
    if key is not None:
        # The request commits before the scheduled wakeup.
        background.add_task(request.app.state.deliver_feedback, key)
    return Receipt(reference=reference)
