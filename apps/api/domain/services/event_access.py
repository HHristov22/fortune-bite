from domain.errors import conflict, stale
from domain.interfaces.events import EventAccess
from domain.policies.group_access import missing


def locked(repo: EventAccess, e, u, allowed, action=None, *, owner=False):
    event = repo.lock(e)
    if not event:
        missing()
    role = repo.membership(event.group_id, u, host=owner)
    if event.status == "closed" or (event.ends_at and event.ends_at <= repo.now()):
        conflict("Баницата вече е прибрана.")
    if action and action.expected_version != event.version:
        stale(event.version)
    if event.status not in allowed:
        conflict("Действието не е разрешено на този етап.")
    return event, role


def changed(repo: EventAccess, event, u, *, status=None):
    if not repo.advance(event, status):
        conflict("Баницата вече е прибрана.")
    return repo.summary(event.id, u)
