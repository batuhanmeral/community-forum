from apps.common.markdown import render_markdown


class TestSpoilerMarkdown:
    def test_user_cannot_pick_other_classes_or_attributes(self):
        out = render_markdown('<span class="spoiler evil" style="position:fixed">x</span>')
        assert "evil" not in out and "style" not in out
        out = render_markdown('<span class="banner">x</span>')
        assert "banner" not in out
        out = render_markdown('<div class="spoiler">x</div>')
        assert "<div" not in out


class TestSpoilerAfterAQuote:
    def test_quote_continuation_line_is_a_spoiler(self):
        # The quote's paragraph may lazily continue onto the line; the text stays hidden.
        out = render_markdown("> quote\n>!secret!<")
        assert out.startswith("<blockquote>")
        assert '<span class="spoiler">secret</span>' in out
        assert "!secret" not in out
