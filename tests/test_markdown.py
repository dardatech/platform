from dardatech_platform.markdown import render_markdown


def test_read_only_markdown():
    html = render_markdown(
        "**Source**\n\n> One\n>\n> > Two\n\n"
        "| A | B |\n|---|---|\n| 3 | 4 |\n\n"
        "<script>alert(1)</script>\n\n"
        "[Source](https://example.org/a?b=2&c=3)\n"
        "![alt](https://example.org/tracker)\n"
        "[local](file:///etc/passwd) [hidden](https://a@example.org) "
        "[relative](../) [bad](javascript:alert(1))"
    )
    assert "<strong>Source</strong>" in html and html.count("<blockquote>") == 2
    assert "<table>" in html and "<script>" not in html
    assert "<img" not in html and "alt" in html
    assert html.count("href=") == 1 and 'href="https://example.org/a?b=2&amp;c=3"' in html
