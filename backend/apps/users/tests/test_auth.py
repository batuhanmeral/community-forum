import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()


@pytest.fixture
def api() -> APIClient:
    return APIClient()


@pytest.fixture
def user(db):
    return User.objects.create_user(
        username="alice", email="alice@example.com", password="StrongPass123!"
    )


@pytest.mark.django_db
class TestLoginRefresh:
    login_url = reverse("api_v1:auth:auth-login")
    refresh_url = reverse("api_v1:auth:auth-refresh")
    logout_url = reverse("api_v1:auth:auth-logout")

    def _login(self, api):
        return api.post(
            self.login_url,
            {"username": "alice", "password": "StrongPass123!"},
            format="json",
        )

    def test_login_returns_access_and_sets_refresh_cookie(self, api, user):
        resp = self._login(api)
        assert resp.status_code == 200
        assert "access" in resp.data
        assert "refresh" not in resp.data
        cookie = resp.cookies["nexus_refresh"]
        assert cookie.value
        assert cookie["httponly"] and cookie["samesite"] == "Strict"
        assert cookie["path"] == "/api/v1/auth/"

    def test_login_rejects_bad_password(self, api, user):
        resp = api.post(
            self.login_url,
            {"username": "alice", "password": "wrong"},
            format="json",
        )
        assert resp.status_code == 401
        assert "nexus_refresh" not in resp.cookies

    def test_refresh_reads_the_cookie_and_rotates_it(self, api, user):
        first = self._login(api).cookies["nexus_refresh"].value
        resp = api.post(self.refresh_url)
        assert resp.status_code == 200
        assert "access" in resp.data and "refresh" not in resp.data
        rotated = resp.cookies["nexus_refresh"].value
        assert rotated and rotated != first

    def test_refresh_ignores_a_token_in_the_body(self, api, user):
        token = self._login(api).cookies["nexus_refresh"].value
        anonymous = APIClient()
        assert (
            anonymous.post(self.refresh_url, {"refresh": token}, format="json").status_code == 401
        )

    def test_login_rejects_form_posts(self, api, user):
        resp = APIClient().post(self.login_url, {"username": "alice", "password": "StrongPass123!"})
        assert resp.status_code == 415
        assert "nexus_refresh" not in resp.cookies
