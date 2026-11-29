import pytest
from django.urls import reverse
from rest_framework.test import APIClient

REGISTER = reverse("api_v1:auth:auth-register")


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def tight_auth_throttle(monkeypatch):
    """Force the 'auth' scope rate down to 2/min for this test."""
    from rest_framework.throttling import ScopedRateThrottle

    monkeypatch.setattr(
        ScopedRateThrottle,
        "THROTTLE_RATES",
        {"auth": "2/min", "vote": "100/min", "write": "100/min"},
    )


def _register_payload(i: int) -> dict:
    return {"username": f"spoof{i}", "email": f"spoof{i}@x.com", "password": "StrongPass123!"}


@pytest.mark.django_db
def test_spoofed_forwarded_for_does_not_reset_throttle(api, tight_auth_throttle):
    statuses = [
        api.post(
            REGISTER, _register_payload(i), format="json", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}"
        ).status_code
        for i in range(3)
    ]
    assert 429 in statuses
