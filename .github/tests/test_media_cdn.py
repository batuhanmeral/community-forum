import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = (ROOT / "frontend/nginx/security-headers.conf.template").read_text()
SCRIPT = ROOT / "frontend/nginx/15-validate-media-cdn-origin.sh"
DOCKERFILE = (ROOT / "frontend/Dockerfile").read_text()


def validate(origin):
    env = {"PATH": os.environ["PATH"], "MEDIA_CDN_ORIGIN": origin}
    return subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True)


def render(origin):
    """What the image's envsubst step produces."""
    return TEMPLATE.replace("${MEDIA_CDN_ORIGIN}", origin)


class MediaCdnTests(unittest.TestCase):
    def test_anything_that_could_widen_the_policy_is_refused(self):
        bad = [
            "*",
            "https://*.example.com",
            "http://cdn.example.com",
            "https://cdn.example.com/media",
            "https://cdn.example.com;script-src *",
            "https://cdn.example.com 'unsafe-inline'",
            "https://cdn.example.com\nscript-src *",
            "https://cdn.example.com'",
            "cdn.example.com",
            "data:",
            "https://",
            "https://-bad.example.com",
        ]
        for origin in bad:
            with self.subTest(origin=origin):
                result = validate(origin)
                self.assertEqual(result.returncode, 1, result.stdout)
                self.assertIn("MEDIA_CDN_ORIGIN rejected", result.stderr)


if __name__ == "__main__":
    unittest.main()
