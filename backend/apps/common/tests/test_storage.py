"""Object storage: upload naming, storage settings validation, S3 options and the media migration."""

import io
import os
import uuid

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.core.management import CommandError, call_command
from PIL import Image

from apps.common.uploads import UuidUpload

# ── upload names ──────────────────────────────────────────────────────────────


def test_upload_names_are_random_and_ignore_the_client_filename():
    upload = UuidUpload("posts")
    name = upload(None, "../../etc/passwd.PNG")
    prefix, filename = name.split("/")
    assert prefix == "posts"
    stem, ext = os.path.splitext(filename)
    assert uuid.UUID(stem) and ext == ".png"
    assert ".." not in name and "passwd" not in name
    assert upload(None, "a.png") != upload(None, "a.png")


@pytest.mark.parametrize("filename", ["x.html", "x.svg", ".htaccess"])
def test_unknown_extensions_never_survive(filename):
    assert UuidUpload("avatars")(None, filename).endswith(".bin")


# ── metadata stripping ────────────────────────────────────────────────────────


def _jpeg_with_exif(size=(64, 48), orientation=1):
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    exif[0x0112] = orientation
    buf = io.BytesIO()
    Image.new("RGB", size, "red").save(buf, format="JPEG", exif=exif.tobytes())
    buf.seek(0)
    return ContentFile(buf.read(), name="holiday.jpg")


@pytest.mark.parametrize("max_side", [32, 4000])  # resized and already-small paths
def test_exif_is_always_stripped(max_side):
    from apps.common.images import downscale_image

    source = _jpeg_with_exif()
    assert Image.open(io.BytesIO(source.read())).getexif().get(0x010F) == "SecretCam"
    source.seek(0)
    result = downscale_image(source, max_side)
    image = Image.open(result)
    assert not image.getexif() and "exif" not in image.info
    assert image.format == "JPEG"


def _animated_gif(comment=b"gps:41.0,29.0"):
    frames = [Image.new("RGB", (8, 8), color).convert("P") for color in ("red", "blue")]
    buf = io.BytesIO()
    frames[0].save(
        buf,
        format="GIF",
        save_all=True,
        append_images=frames[1:],
        duration=80,
        loop=0,
        comment=comment,
    )
    return buf.getvalue()


def test_animated_images_are_re_encoded_renamed_and_typed_from_content():
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.common.images import downscale_image

    hostile = SimpleUploadedFile("evil.html", _animated_gif(), content_type="text/html")
    result = downscale_image(hostile, 4000)
    assert result.content_type == "image/gif" and result.name.endswith(".gif")
    data = result.read()
    assert b"gps:41.0,29.0" not in data
    image = Image.open(io.BytesIO(data))
    assert image.is_animated and image.n_frames == 2 and not image.info.get("comment")


# ── settings ──────────────────────────────────────────────────────────────────


# ── migrate_media_to_s3 ───────────────────────────────────────────────────────


@pytest.fixture
def media(tmp_path, settings):
    source = tmp_path / "local"
    target = tmp_path / "remote"
    source.mkdir()
    target.mkdir()
    settings.MEDIA_ROOT = str(source)
    settings.STORAGES = {
        **settings.STORAGES,
        "default": {
            "BACKEND": "django.core.files.storage.FileSystemStorage",
            "OPTIONS": {"location": str(target)},
        },
    }
    return FileSystemStorage(location=str(source)), FileSystemStorage(location=str(target))


@pytest.fixture
def uploads(db, media):
    from apps.communities.models import Community
    from apps.posts.models import Post
    from apps.users.models import User

    local, _ = media
    user = User.objects.create_user(username="alice", email="a@example.test", password="x")
    community = Community.objects.create(slug="c", name="C", creator=user)
    local.save("avatars/a.png", ContentFile(b"avatar-bytes"))
    local.save("posts/p.jpg", ContentFile(b"post-bytes"))
    User.objects.filter(pk=user.pk).update(avatar="avatars/a.png")
    Post.objects.create(author=user, community=community, title="t", image="posts/p.jpg")
    return user


def run(*args, **kwargs):
    out = io.StringIO()
    call_command("migrate_media_to_s3", *args, stdout=out, **kwargs)
    return out.getvalue()


def test_copies_every_referenced_file_and_is_idempotent(media, uploads):
    _, remote = media
    first = run()
    assert remote.exists("avatars/a.png") and remote.exists("posts/p.jpg")
    assert remote.open("avatars/a.png").read() == b"avatar-bytes"
    assert "copied 2" in first
    second = run()
    assert "copied 0" in second and "already there 2" in second


def test_path_traversal_names_are_refused(media, uploads, tmp_path):
    from apps.posts.models import Post

    secret = tmp_path / "secret.txt"
    secret.write_text("top secret")
    Post.objects.update(image="../secret.txt")
    with pytest.raises(CommandError, match="problem"):
        run()
    # Nothing was written outside the destination and the file outside MEDIA_ROOT was not read.
    assert sorted(p.name for p in tmp_path.iterdir()) == ["local", "remote", "secret.txt"]
    assert (tmp_path / "secret.txt").read_text() == "top secret"


# ── S3 object parameters ──────────────────────────────────────────────────────


# ── migrate command robustness ────────────────────────────────────────────────


def test_symlinks_inside_media_root_are_not_followed(media, uploads, tmp_path):
    from apps.posts.models import Post

    outside = tmp_path / "outside.txt"
    outside.write_text("private")
    (tmp_path / "local" / "posts" / "link.jpg").symlink_to(outside)
    Post.objects.update(image="posts/link.jpg")
    with pytest.raises(CommandError, match="problem"):
        run()
    _, remote = media
    assert not remote.exists("posts/link.jpg")
