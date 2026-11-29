"""Review fixes for two-factor authentication: atomic limits, admin, recovery, generations."""

import io
import threading

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from rest_framework.exceptions import Throttled
from rest_framework.test import APIClient

from apps.users import mfa
from apps.users.models import MfaDevice, MfaFailure, MfaRecoveryCode
from apps.users.tests import test_mfa as base
from apps.users.tests.test_mfa import PASSWORD, challenge_token, enrol, login, verify

# Fixtures shared with the main MFA module (the autouse key fixture comes along).
mfa_key = base.mfa_key
user = base.user
clock = base.clock

User = get_user_model()


# ── #2 attempts are reserved atomically ───────────────────────────────────────


def _run_parallel(count, target):
    from django.db import connection

    def wrapper(i):
        try:
            target(i)
        finally:
            connection.close()

    threads = [threading.Thread(target=wrapper, args=(i,)) for i in range(count)]
    [t.start() for t in threads]
    [t.join() for t in threads]


@pytest.mark.django_db(transaction=True)
def test_parallel_guesses_cannot_exceed_the_per_user_limit(user, clock):
    enrol(user, clock)
    outcomes = []

    def guess(_):
        try:
            outcomes.append(mfa.verify_second_factor(user, "000000", ip=None, kind="verify"))
        except Throttled:
            outcomes.append("throttled")

    _run_parallel(16, guess)
    assert MfaFailure.objects.filter(user=user).count() == mfa.LOCKOUT_FAILURES
    assert outcomes.count("throttled") == 16 - mfa.LOCKOUT_FAILURES
    assert outcomes.count(None) == mfa.LOCKOUT_FAILURES


# ── #7 digits and spaces ──────────────────────────────────────────────────────


# ── #6 SECRET_KEY rotation ────────────────────────────────────────────────────


# ── #4 recovery without the encryption key, reset command ─────────────────────


@pytest.mark.django_db
def test_reset_mfa_for_one_user(user, clock):
    other = User.objects.create_user(username="bob", email="b@example.test", password=PASSWORD)
    enrol(user, clock)
    enrol(other, clock)
    stolen = APIClient()
    login_after = verify(stolen, challenge_token(user), enrol_codes(user))
    assert login_after.status_code == 200
    out = io.StringIO()
    call_command("reset_mfa", user="alice", stdout=out)
    assert not MfaDevice.objects.filter(user=user).exists()
    assert not MfaRecoveryCode.objects.filter(user=user).exists()
    assert MfaDevice.objects.filter(user=other).exists()
    assert stolen.post("/api/v1/auth/refresh/").status_code == 401  # sessions revoked
    assert "mfa_required" not in login(APIClient()).data


def enrol_codes(user):
    """A fresh recovery code for `user` (the API only hands them out once)."""
    return mfa.replace_recovery_codes(user)[0]


# ── #5 auth generation ────────────────────────────────────────────────────────


@pytest.mark.django_db
def test_a_refresh_token_minted_before_the_bump_is_refused_even_if_not_blacklisted(user, clock):
    from apps.users.tokens import NexusRefreshToken

    stale = NexusRefreshToken.for_user(user)
    enrol(user, clock)
    # Simulate the race: the token slipped in after the blacklist sweep.
    api = APIClient()
    api.cookies["nexus_refresh"] = str(stale)
    assert api.post("/api/v1/auth/refresh/").status_code == 401


# ── #3 Django admin ───────────────────────────────────────────────────────────


@pytest.fixture
def staff(db):
    return User.objects.create_user(
        username="boss",
        email="boss@example.test",
        password=PASSWORD,
        is_staff=True,
        is_superuser=True,
    )


def admin_login(client, username="boss", otp=None):
    data = {"username": username, "password": PASSWORD, "next": "/admin/"}
    if otp is not None:
        data["otp"] = otp
    return client.post("/admin/login/", data)


@pytest.mark.django_db
def test_admin_login_demands_the_second_factor_for_staff_with_a_device(staff, clock):
    secret, codes = enrol(staff, clock)
    client = Client()
    no_code = admin_login(client)
    assert no_code.status_code == 200 and "_auth_user_id" not in client.session
    assert admin_login(client, otp="000000").status_code == 200
    assert "_auth_user_id" not in client.session
    clock["step"] += 1
    ok = admin_login(client, otp=mfa.totp(secret, clock["step"]))
    assert ok.status_code == 302 and "_auth_user_id" in client.session
