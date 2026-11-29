import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from django.urls import reverse
from rest_framework.test import APIClient

User = get_user_model()
ME = reverse("api_v1:users:users-me")


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def alice(db):
    return User.objects.create_user(username="alice", email="a@x.com", password="StrongPass123!")


@pytest.fixture
def bob(db):
    user = User.objects.create_user(username="bob", email="b@x.com", password="StrongPass123!")
    user.email_verified = True
    user.save(update_fields=["email_verified"])
    return user


@pytest.mark.django_db(transaction=True)
class TestMeUpdate:
    def test_username_is_read_only(self, api, alice, bob):
        api.force_authenticate(bob)
        assert api.patch(ME, {"username": "Alice"}, format="json").status_code == 200
        bob.refresh_from_db()
        assert bob.username == "bob"
        assert (
            APIClient().get(reverse("api_v1:users:users-profile", args=["alice"])).status_code
            == 200
        )

    def test_email_change_requires_reverification(self, api, bob):
        api.force_authenticate(bob)
        resp = api.patch(
            ME,
            {"email": "new@x.com", "current_password": "StrongPass123!"},
            format="json",
        )
        assert resp.status_code == 200
        assert "current_password" not in resp.data
        bob.refresh_from_db()
        assert bob.email == "new@x.com"
        assert bob.email_verified is False
        assert mail.outbox[-1].to == ["new@x.com"]
