from apps.common.markdown import render_markdown
from apps.common.text_match import link_targets


def test_link_targets_decode_hidden_link_destinations():
    for body in ("[click](https://sp&#97;mmy.example)", "[click](https://%73pammy.example)"):
        assert "https://spammy.example" in link_targets(render_markdown(body))
