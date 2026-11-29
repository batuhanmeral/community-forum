"""Two-factor authentication: TOTP, recovery codes and the abuse cases of the threat model."""

import pytest
from cryptography.fernet import Fernet
from django.contrib.auth import get_user_model
from django.core.management import call_command
from rest_framework.test import APIClient

from apps.users import mfa
from apps.users.models import MfaDevice, MfaFailure, MfaRecoveryCode

User = get_user_model()
PASSWORD = "StrongPass123!"
LOGIN = "/api/v1/auth/login/"
VERIFY = "/api/v1/auth/mfa/verify/"
ME = "/api/v1/users/me/mfa/"
GENERIC = {"detail": "Invalid or expired verification."}

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def mfa_key(settings):
    settings.MFA_ENCRYPTION_KEY = Fernet.generate_key().decode()
    # Enrolment hashes ten recovery codes; PBKDF2 would make this module needlessly slow.
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def user():
    return User.objects.create_user(username="alice", email="alice@example.com", password=PASSWORD)


@pytest.fixture
def clock(monkeypatch):
    """Controllable TOTP time step."""
    state = {"step": 1_000_000}
    monkeypatch.setattr(mfa, "current_step", lambda: state["step"])
    return state


def login(api, username="alice", password=PASSWORD):
    return api.post(LOGIN, {"username": username, "password": password}, format="json")


def enrol(user, clock):
    """Enable MFA for `user` through the API; returns (secret, recovery_codes, step)."""
    api = APIClient()
    api.force_authenticate(user)
    secret = api.post(ME + "setup/", {"password": PASSWORD}, format="json").data["secret"]
    clock["step"] += 1
    step = clock["step"]
    resp = api.post(ME + "confirm/", {"code": mfa.totp(secret, step)}, format="json")
    assert resp.status_code == 200, resp.data
    return secret, resp.data["recovery_codes"]


def challenge_token(user):
    api = APIClient()
    resp = login(api)
    assert resp.status_code == 200 and resp.data["mfa_required"] is True
    return resp.data["mfa_token"]


def verify(api, token, code):
    return api.post(VERIFY, {"mfa_token": token, "code": code}, format="json")


# ── primitives ────────────────────────────────────────────────────────────────


def test_secret_is_encrypted_at_rest(user, clock):
    secret, _ = enrol(user, clock)
    raw = bytes(MfaDevice.objects.get(user=user).secret_encrypted)
    assert secret.encode() not in raw
    assert mfa.decrypt_secret(raw) == secret


def test_recovery_codes_are_hashed(user, clock):
    _, codes = enrol(user, clock)
    assert len(codes) == 10 and len(set(codes)) == 10
    stored = list(MfaRecoveryCode.objects.filter(user=user).values_list("code_hash", flat=True))
    assert len(stored) == 10
    assert not any(code in h or code.replace("-", "") in h for h in stored for code in codes)


# ── availability ──────────────────────────────────────────────────────────────


def test_login_never_skips_the_factor_when_the_key_disappears(user, clock, settings):
    enrol(user, clock)
    settings.MFA_ENCRYPTION_KEY = ""
    resp = login(APIClient())
    # Still a challenge (recovery codes need no key); never a session.
    assert resp.status_code == 200 and resp.data["mfa_required"] is True
    assert "access" not in resp.data and "nexus_refresh" not in resp.cookies


# ── enrolment ─────────────────────────────────────────────────────────────────


# ── login ─────────────────────────────────────────────────────────────────────


def test_password_alone_never_yields_a_session(user, clock):
    enrol(user, clock)
    resp = login(APIClient())
    assert resp.status_code == 200
    assert set(resp.data) == {"mfa_required", "mfa_token"}
    assert "nexus_refresh" not in resp.cookies


def test_wrong_password_looks_identical_for_mfa_plain_and_unknown_users(user, clock):
    other = User.objects.create_user(username="bob", email="b@example.com", password=PASSWORD)
    enrol(user, clock)
    bodies = [
        login(APIClient(), "alice", "bad"),
        login(APIClient(), "bob", "bad"),
        login(APIClient(), "nobody", "bad"),
    ]
    assert {r.status_code for r in bodies} == {401}
    assert bodies[0].data == bodies[1].data == bodies[2].data
    assert other


def test_verify_with_totp_issues_the_session(user, clock):
    secret, _ = enrol(user, clock)
    token = challenge_token(user)
    clock["step"] += 1
    api = APIClient()
    resp = verify(api, token, mfa.totp(secret, clock["step"]))
    assert resp.status_code == 200
    assert resp.data["access"] and "refresh" not in resp.data
    assert "nexus_refresh" in resp.cookies
    assert api.post("/api/v1/auth/refresh/").status_code == 200


def test_totp_code_cannot_be_replayed(user, clock):
    secret, _ = enrol(user, clock)
    clock["step"] += 1
    code = mfa.totp(secret, clock["step"])
    assert verify(APIClient(), challenge_token(user), code).status_code == 200
    replay = verify(APIClient(), challenge_token(user), code)
    assert replay.status_code == 401 and replay.data == GENERIC


# ── brute force ───────────────────────────────────────────────────────────────


def test_five_failures_lock_the_user_even_for_the_right_code(user, clock):
    secret, _ = enrol(user, clock)
    api = APIClient()
    token = challenge_token(user)
    for _ in range(5):
        resp = verify(api, token, "000000")
        assert resp.status_code == 401 and resp.data == GENERIC
    assert MfaFailure.objects.filter(user=user).count() == 5
    clock["step"] += 1
    right = mfa.totp(secret, clock["step"])
    # The challenge itself is burnt after 5 attempts, even for the right code.
    assert verify(api, token, right).status_code == 401
    # A brand new challenge (fresh password login) is locked too: the limit is per user.
    assert verify(APIClient(), challenge_token(user), right).status_code == 429
    assert "nexus_refresh" not in api.cookies


# ── recovery codes ────────────────────────────────────────────────────────────


def test_recovery_code_works_once(user, clock):
    _, codes = enrol(user, clock)
    first = verify(APIClient(), challenge_token(user), codes[0])
    assert first.status_code == 200 and first.data["recovery_codes_remaining"] == 9
    second = verify(APIClient(), challenge_token(user), codes[0])
    assert second.status_code == 401 and second.data == GENERIC
    assert MfaRecoveryCode.objects.filter(user=user, used_at__isnull=True).count() == 9


def test_another_users_recovery_code_is_useless(user, clock):
    other = User.objects.create_user(username="bob", email="b@example.com", password=PASSWORD)
    _, mine = enrol(user, clock)
    enrol(other, clock)
    bob_token = APIClient().post(LOGIN, {"username": "bob", "password": PASSWORD}, format="json")
    assert verify(APIClient(), bob_token.data["mfa_token"], mine[0]).status_code == 401


# ── management ────────────────────────────────────────────────────────────────


def authed(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


def test_disable_needs_password_and_a_valid_code(user, clock):
    secret, _ = enrol(user, clock)
    api = authed(user)
    clock["step"] += 1
    code = mfa.totp(secret, clock["step"])
    assert (
        api.post(ME + "disable/", {"password": "bad", "code": code}, format="json").status_code
        == 400
    )
    assert (
        api.post(
            ME + "disable/", {"password": PASSWORD, "code": "000000"}, format="json"
        ).status_code
        == 400
    )
    assert api.get(ME).data["enabled"] is True
    assert (
        api.post(ME + "disable/", {"password": PASSWORD, "code": code}, format="json").status_code
        == 200
    )
    assert not MfaDevice.objects.filter(user=user).exists()
    assert not MfaRecoveryCode.objects.filter(user=user).exists()
    assert "mfa_required" not in login(APIClient()).data


# ── session revocation ────────────────────────────────────────────────────────


# ── password reset must not bypass MFA ────────────────────────────────────────


def test_password_reset_does_not_bypass_mfa(user, clock):
    from django.contrib.auth.tokens import default_token_generator
    from django.utils.encoding import force_bytes
    from django.utils.http import urlsafe_base64_encode

    enrol(user, clock)
    api = APIClient()
    resp = api.post(
        "/api/v1/auth/password-reset/confirm/",
        {
            "uid": urlsafe_base64_encode(force_bytes(user.pk)),
            "token": default_token_generator.make_token(user),
            "new_password": "BrandNewPass789!",
        },
        format="json",
    )
    assert resp.status_code == 204
    after = login(APIClient(), password="BrandNewPass789!")
    assert after.status_code == 200 and after.data["mfa_required"] is True
    assert "access" not in after.data and MfaDevice.objects.filter(user=user).exists()


# ── account lifecycle ─────────────────────────────────────────────────────────


def test_export_never_contains_mfa_secrets(user, clock):
    import json

    from apps.users.services import export_account

    secret, codes = enrol(user, clock)
    exported = json.dumps(export_account(user))
    assert secret not in exported and "secret" not in exported.lower()
    assert not any(code in exported for code in codes)


# ── key rotation ──────────────────────────────────────────────────────────────


def test_rotation_keeps_old_ciphertext_readable_and_reencrypts(user, clock, settings):
    secret, _ = enrol(user, clock)
    old_key = settings.MFA_ENCRYPTION_KEY
    new_key = Fernet.generate_key().decode()
    settings.MFA_ENCRYPTION_KEY = f"{new_key},{old_key}"
    assert mfa.decrypt_secret(bytes(MfaDevice.objects.get(user=user).secret_encrypted)) == secret
    call_command("rotate_mfa_keys", verbosity=0)
    settings.MFA_ENCRYPTION_KEY = new_key  # the old key can now be retired
    assert mfa.decrypt_secret(bytes(MfaDevice.objects.get(user=user).secret_encrypted)) == secret
    settings.MFA_ENCRYPTION_KEY = old_key
    with pytest.raises(mfa.MfaUnavailable):
        mfa.decrypt_secret(bytes(MfaDevice.objects.get(user=user).secret_encrypted))
