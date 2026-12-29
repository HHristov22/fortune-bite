"""Identity rules in isolation, using only the domain ports."""

from dataclasses import dataclass, field, replace
from unittest.mock import Mock, call, create_autospec
from uuid import UUID, uuid4

import pytest

from domain.errors import DomainError
from domain.identity import CodeMail, Membership, SignupDetails
from domain.interfaces.auth import CredentialStore, ProfileStore
from domain.security import digest
from domain.services.auth_codes import CodeDelivery, CodeService
from domain.services.auth_credentials import CredentialService
from domain.services.auth_profiles import ProfileService
from domain.services.auth_sessions import SessionService


def codes(ports):
    return CodeService(
        ports.store,
        ports.accounts,
        ports.signatures,
        ports.limit,
        ports.configured,
        ports,
        CodeDelivery(ports.send, ports.revoke),
    )


def test_signup_commits_challenge_before_delivery():
    ports = Mock()
    details = SignupDetails(
        "Яна", "Иванова", "Иванова", 1, "female", "yana@example.test"
    )
    cid = codes(ports).issue_signup(details)
    mail = ports.send.call_args.args[0]
    assert (mail.challenge_id, mail.email, mail.purpose) == (
        cid,
        details.email,
        "register",
    )
    assert ports.mock_calls[-3:] == [
        call.store.replace_signup(
            cid,
            ports.signatures.sign.return_value,
            ports.signatures.signup_binding.return_value,
        ),
        call.commit(),
        call.send(mail),
    ]


def test_signup_failed_sender_cannot_leave_its_code_usable():
    ports = Mock()
    ports.send.return_value = False
    details = SignupDetails(
        "Яна", "Иванова", "Иванова", 1, "female", "yana@example.test"
    )
    with pytest.raises(DomainError) as error:
        codes(ports).issue_signup(details)
    assert error.value.detail["code"] == "mail_unavailable"
    mail = ports.send.call_args.args[0]
    assert ports.mock_calls[-3:] == [
        call.commit(),
        call.send(mail),
        call.revoke(mail.challenge_id),
    ]


def test_raised_sender_error_revokes_the_specific_challenge():
    ports = Mock()
    ports.send.side_effect = RuntimeError("sender failed")
    mail = CodeMail(uuid4(), "yana@example.test", "123456", "confirm")
    with pytest.raises(RuntimeError, match="sender failed"):
        codes(ports).delivery.deliver(mail)
    ports.revoke.assert_called_once_with(mail.challenge_id)


def test_wrong_code_commits_attempt_but_success_waits_for_account_changes():
    ports = Mock()
    ports.signatures.signup_binding.return_value = b"binding"
    ports.signatures.sign.return_value = b"signed"
    ports.store.pending_signup.return_value = b"different"
    cid = uuid4()
    service = codes(ports)
    with pytest.raises(DomainError) as error:
        service.consume_signup(cid, "123456", "yana@example.test")
    assert error.value.detail["code"] == "invalid_code"
    assert ports.mock_calls[-2:] == [call.store.increment_attempts(cid), call.commit()]
    ports.store.mark_used.assert_not_called()

    ports.reset_mock()
    ports.store.pending_signup.return_value = b"signed"
    service.consume_signup(cid, "654321", "yana@example.test")
    ports.store.mark_used.assert_called_once_with(cid)
    ports.commit.assert_not_called()


def test_session_rotation_keeps_raw_credentials_out_of_storage():
    store = Mock()
    uid, previous = uuid4(), uuid4()
    grant = SessionService(store).replace_all(uid, "yan1234", previous)
    assert store.mock_calls == [
        call.revoke_all(uid),
        call.revoke(previous),
        call.add(uid, digest(grant.token), digest(grant.csrf)),
    ]
    assert grant.token not in repr(grant) and grant.csrf not in repr(grant)


@dataclass(frozen=True, repr=False)
class AccountCopy:
    id: UUID = field(default_factory=uuid4)
    username: str = "usr0000"
    email: str = "before@example.test"
    gender: str = "male"
    email_verified: bool = False
    recovery_key_digest: bytes = digest("test-key")


def test_profile_writes_and_rereads_an_independent_account_copy():
    original = AccountCopy()
    persisted = {original.id: original}
    profiles = create_autospec(ProfileStore, instance=True, spec_set=True)
    credentials, code = Mock(), Mock()
    credentials.check_owner.side_effect = lambda uid, _: replace(persisted[uid])

    def save_profile(uid, *, email, gender):
        persisted[uid] = replace(persisted[uid], email=email, gender=gender)
        return replace(persisted[uid])

    profiles.save_profile.side_effect = save_profile
    service = ProfileService(profiles, credentials, code, Mock())
    updated = service.edit(original.id, "pass", "after@example.test", "female")
    reread = credentials.check_owner(original.id, "pass")
    assert updated == reread and updated is not reread
    assert (reread.email, reread.gender) == ("after@example.test", "female")
    assert original.email == "before@example.test"
    code.revoke.assert_called_once_with(original.id)


def test_recovery_key_and_confirmation_do_not_mutate_a_locked_copy():
    account = AccountCopy()
    profiles = create_autospec(ProfileStore, instance=True, spec_set=True)
    credentials, code = Mock(), Mock()
    credentials.check_owner.return_value = code.consume.return_value = account
    service = ProfileService(profiles, credentials, code, Mock())
    key = service.recovery_key(account.id, "pass")
    profiles.set_recovery_key.assert_called_once_with(account.id, digest(key))
    confirmed = service.confirm(account.id, uuid4(), "123456")
    profiles.confirm_email.assert_called_once_with(account.id)
    assert confirmed is profiles.confirm_email.return_value


@pytest.mark.parametrize("by_mail", [True, False])
def test_password_replacement_explicitly_saves_proof_of_email(by_mail):
    profile = AccountCopy()
    store = create_autospec(CredentialStore, instance=True, spec_set=True)
    passwords, code, sessions = Mock(), Mock(), Mock()
    code.consume.return_value = store.by_username.return_value = profile
    service = CredentialService(store, passwords, code, sessions, Mock(), Mock(), str)
    if by_mail:
        service.reset(uuid4(), "123456", "new", "test", None)
    else:
        service.recover(profile.username, "test-key", "new", "test", None)
    store.reset_password.assert_called_once_with(
        profile.id, passwords.hash.return_value, email_verified=by_mail
    )
    sessions.replace_all.assert_called_once_with(profile.id, profile.username, None)


def test_address_release_is_saved_even_with_an_immutable_account():
    account, nonce = AccountCopy(), "nonce"
    ports = Mock()
    ports.store.account_id.return_value = account.id
    ports.accounts.by_id.return_value = account
    ports.signatures.sign.return_value = b"signature"
    ports.store.pending.return_value = (
        b"signature",
        digest(nonce + ":" + account.email),
    )
    codes(ports).release(uuid4(), "123456", account.email, nonce, "test")
    ports.accounts.release_email.assert_called_once_with(account.id)


def test_new_membership_cancels_closure_before_any_transfer():
    ports = Mock()
    profile = ProfileService(
        ports.profiles, ports.credentials, ports.codes, ports.limit
    )
    uid, first, new = uuid4(), uuid4(), uuid4()
    ports.profiles.lock_memberships.return_value = {first}
    ports.profiles.active_memberships.return_value = [
        Membership(first, owner=True, archived=False),
        Membership(new, owner=False, archived=False),
    ]
    with pytest.raises(DomainError) as error:
        profile.delete(uid, "password")
    assert error.value.detail["code"] == "membership_changed"
    assert ports.mock_calls == [
        call.limit(f"close-account:{uid}", 5, 600),
        call.profiles.lock_memberships(uid),
        call.credentials.verify_owner(uid, "password"),
        call.profiles.active_memberships(uid),
    ]
