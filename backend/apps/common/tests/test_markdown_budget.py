from apps.common.markdown import render_markdown

# Short rows get padded to the header's width: ~1.4 k chars become 65 k empty cells.
PADDED_TABLE = "|" + "a|" * 181 + "\n|" + "-|" * 181 + "\n" + "x\n" * 362 + "\n"


def test_amplifying_input_falls_back_to_escaped_source():
    out = render_markdown(PADDED_TABLE)
    assert "<table" not in out
    assert "|a|a|" in out
