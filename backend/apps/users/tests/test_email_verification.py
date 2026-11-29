import re

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()

REGISTER = reverse("api_v1:auth:auth-register")
VERIFY = reverse("api_v1:auth:auth-verify-email")


@pytest.fixture
def api():
    return APIClient()


def _link_params(body: str) -> dict:
    match = re.search(r"verify-email\?uid=(?P<uid>[^&]+)&token=(?P<token>\S+)", body)
    assert match, f"no verification link in email body: {body}"
    return match.groupdict()


@pytest.mark.django_db(transaction=True)
class TestEmailVerification:
    def _register(self, api):
        resp = api.post(
            REGISTER,
            {"username": "bob", "email": "b@x.com", "password": "StrongPass123!"},
            format="json",
        )
        assert resp.status_code == 201
        return User.objects.get(username="bob")

    def test_verify_flow_sets_flag(self, api):
        user = self._register(api)
        assert user.email_verified is False
        params = _link_params(mail.outbox[0].body)
        resp = api.post(VERIFY, params, format="json")
        assert resp.status_code == 200
        user.refresh_from_db()
        assert user.email_verified is True
