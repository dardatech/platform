"""Read-only CommonMark for untrusted documents. Install the markdown extra."""

from html import escape
from urllib.parse import urlsplit

from markdown_it import MarkdownIt


def _web_link(value: str) -> bool:
    if len(value) > 4096 or any(ord(c) < 32 for c in value):
        return False
    try:
        url = urlsplit(value)
        return bool(
            url.scheme in {"https", "http"}
            and url.hostname
            and url.username is None
            and url.password is None
        )
    except ValueError:
        return False


def render_markdown(text: str) -> str:
    """Use Docsrc's preview rules. No raw HTML, relative links or image requests."""
    parser = MarkdownIt("commonmark", {"html": False, "maxNesting": 20, "breaks": True})
    parser.enable(["table", "strikethrough"])
    parser.validateLink = _web_link
    tokens = parser.parse(text)
    count = len(tokens)
    for block in tokens:
        count += len(block.children or ())
        if count > 16000:
            return '<p class="reading-text">' + escape(text) + "</p>"
        for token in block.children or ():
            if token.type == "image":
                token.type = "text"
                token.content = "[Image" + (": " + token.content if token.content else "") + "]"
            elif token.type == "link_open":
                token.attrSet("rel", "noopener noreferrer")
                token.attrSet("target", "_blank")
    return parser.renderer.render(tokens, parser.options, {})
