"""Wire concrete adapters at the application boundary, once per app."""

from functools import partial

from fastapi import FastAPI
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from config.settings import cloud, env
from data import auth_credentials, auth_mail
from data.audio import formats, lifecycle, playback, queue
from data.database import runtime
from data.database.auth import AuthTransactions
from data.database.runtime import configured, limit
from data.inbox_stream import subscribe
from data.jobs import feedback, maintenance
from data.repositories.accounts import AccountRepository
from data.repositories.audio import PostgresAudioRepository
from data.repositories.auth_codes import ChallengeRepository
from data.repositories.auth_sessions import SessionRepository
from data.repositories.draws import PostgresDrawRepository
from data.repositories.events import PostgresEventRepository
from data.repositories.feedback import PostgresFeedbackOutbox
from data.repositories.groups import PostgresGroupRepository
from data.repositories.invitations import PostgresInvitationRepository
from data.repositories.memberships import PostgresMembershipRepository
from domain.errors import DomainError
from domain.services.audio import AudioService
from domain.services.auth import AuthService
from domain.services.auth_codes import CodeDelivery, CodeService
from domain.services.auth_credentials import CredentialService
from domain.services.auth_profiles import ProfileService
from domain.services.auth_registration import RegistrationService
from domain.services.auth_sessions import SessionService
from domain.services.draws import DrawQueries, DrawService
from domain.services.feedback import FeedbackService
from domain.services.groups import GroupQueries, GroupService
from domain.services.invitations import InvitationQueries, InvitationService
from domain.services.memberships import MembershipQueries, MembershipService
from presentation.errors import HANDLERS, ErrorHandlers, conflict, unavailable
from presentation.schemas.auth import normalize_email


def build_auth(db: Session) -> AuthService:
    accounts = AccountRepository(db)
    independent = AuthTransactions(runtime.engine)
    charge = partial(limit, db)
    codes = CodeService(
        store=ChallengeRepository(db),
        accounts=accounts,
        signatures=auth_credentials,
        limit=charge,
        configured=configured,
        work=db,
        delivery=CodeDelivery(auth_mail.deliver_code, independent.revoke_undelivered),
    )
    sessions = SessionService(SessionRepository(db))
    registration = RegistrationService(
        accounts, auth_credentials, codes, sessions, charge, independent
    )
    credentials = CredentialService(
        accounts,
        auth_credentials,
        codes,
        sessions,
        charge,
        independent,
        normalize_email=normalize_email,
    )
    profiles = ProfileService(accounts, credentials, codes, charge)
    return AuthService(codes, sessions, registration, credentials, profiles)


def build_feedback(db):
    return FeedbackService(
        PostgresFeedbackOutbox(db), env["INVITE_PEPPER"].encode(), feedback.owner_for
    )


EXCEPTION_HANDLERS: ErrorHandlers = {
    **HANDLERS,
    IntegrityError: conflict,
    SQLAlchemyError: unavailable,
}


def configure(app: FastAPI):
    if DomainError not in app.exception_handlers:
        app.add_exception_handler(DomainError, HANDLERS[DomainError])
    state = app.state
    state.session = runtime.get_db
    state.session_user = runtime.session_user
    state.configured = runtime.configured
    state.revision = lambda: runtime.revision()
    state.auth = build_auth
    state.group_queries = lambda db: GroupQueries(PostgresGroupRepository(db))
    state.invitation_queries = lambda db: InvitationQueries(
        PostgresInvitationRepository(db)
    )
    state.invitations = lambda db: InvitationService(PostgresInvitationRepository(db))
    state.membership_queries = lambda db: MembershipQueries(
        PostgresMembershipRepository(db)
    )
    state.memberships = lambda db: MembershipService(PostgresMembershipRepository(db))
    state.groups = lambda db: GroupService(PostgresGroupRepository(db))
    state.draw_queries = lambda db: DrawQueries(PostgresDrawRepository(db))
    state.draws = lambda db: DrawService(PostgresDrawRepository(db), db)
    state.events = PostgresEventRepository
    state.inbox_subscription = subscribe
    state.feedback = build_feedback
    state.deliver_feedback = lambda key: feedback.drain(key)
    state.audio = lambda db: AudioService(
        PostgresAudioRepository(db), playback, db, formats.matches_fingerprint
    )
    state.cloud = cloud
    state.after_queue_commit = queue.after_queue_commit
    state.drain_after_close = lifecycle.drain_after_close
    state.drain_audio = maintenance.drain
    state.expire_audio = maintenance.expire_audio
    state.tick = maintenance.tick
    state.daily = maintenance.daily
