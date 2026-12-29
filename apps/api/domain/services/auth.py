"""Identity use cases that share a single unit of work."""

from dataclasses import dataclass

from domain.services.auth_codes import CodeService
from domain.services.auth_credentials import CredentialService
from domain.services.auth_profiles import ProfileService
from domain.services.auth_registration import RegistrationService
from domain.services.auth_sessions import SessionService


@dataclass(frozen=True)
class AuthService:
    codes: CodeService
    sessions: SessionService
    registration: RegistrationService
    credentials: CredentialService
    profiles: ProfileService
