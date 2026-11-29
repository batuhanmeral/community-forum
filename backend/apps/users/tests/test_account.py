import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()


OLD_PW = "OldStrongPass123!"


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password=OLD_PW)


@pytest.mark.django_db
class TestNsfwPreference:
    def test_public_profile_hides_email_and_pref(self, api, alice):
        resp = api.get(reverse("api_v1:users:users-profile", args=["alice"]))
        assert "email" not in resp.data
        assert "show_nsfw" not in resp.data
