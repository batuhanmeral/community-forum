import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="x")


@pytest.fixture
def bob(db):
    return User.objects.create_user(username="bob", email="b@x.com", password="x")


@pytest.fixture
def carol(db):
    return User.objects.create_user(username="carol", email="c@x.com", password="x")


def profile_url(username):
    return reverse("api_v1:users:users-profile", args=[username])


@pytest.mark.django_db
class TestProfile:
    def test_profile_hides_email(self, api, alice):
        resp = api.get(profile_url("alice"))
        assert resp.status_code == 200
        assert "email" not in resp.data
        assert resp.data["username"] == "alice"
