import pytest

from apps.common.markdown import _safe_href, render_markdown


class TestMarkdown:
    @pytest.mark.parametrize(
        "src, absent, present",
        [
            pytest.param("<script>alert(1)</script>hello", ("<script",), ("hello",), id="script"),
            pytest.param(
                '<span class="fixed inset-0 z-50">fake banner</span>',
                ("class=",),
                ("fake banner",),
                id="arbitrary-span-class",
            ),
            pytest.param(
                "![pixel](https://tracker.example/p.gif)",
                ("<img", "tracker.example"),
                (),
                id="inline-image",
            ),
        ],
    )
    def test_unsafe_markup_is_stripped(self, src, absent, present):
        out = render_markdown(src)
        for fragment in absent:
            assert fragment not in out
        for fragment in present:
            assert fragment in out

    def test_attributed_tags_inside_code_do_not_disable_raw_html(self):
        sample = "```html\n" + '<u title="x">\n' * 40 + "```\n\n"
        generics = "`HashMap<String, Vec<u8>>` " * 40
        out = render_markdown(sample + generics + "H<sub>2</sub>O")
        assert "<sub>2</sub>" in out


@pytest.mark.parametrize(
    "src",
    [
        pytest.param("[x](javascript:alert(1))", id="javascript"),
        pytest.param("[a](//evil.com)", id="protocol-relative"),
        pytest.param("[a](../x)", id="parent-relative"),
        pytest.param('<a href=" //evil.com">a</a>', id="leading-space"),
    ],
)
def test_disallowed_href_is_dropped(src):
    assert "href" not in render_markdown(src)


def test_safe_href_rejects_schemes_outside_the_allowlist():
    # nh3 does not re-check url_schemes on the value the attribute filter returns.
    assert _safe_href("java\tscript:alert(1)") is None
