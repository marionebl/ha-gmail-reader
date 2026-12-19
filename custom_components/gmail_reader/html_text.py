"""Plain text and links from an HTML mail body (shop mails often have no text/plain part)."""

from __future__ import annotations

from html.parser import HTMLParser

MAX_LINKS = 20
_SKIP = {"style", "script", "head"}
_BREAK = {"br", "p", "div", "tr", "li", "h1", "h2", "h3", "table"}


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text: list[str] = []
        self.links: list[dict[str, str]] = []
        self._skip = 0
        self._href: str | None = None
        self._label: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _SKIP:
            self._skip += 1
        elif tag in _BREAK:
            self.text.append("\n")
        elif tag == "a":
            href = dict(attrs).get("href") or ""
            self._href = href if href.startswith("http") else None
            self._label = []

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP and self._skip:
            self._skip -= 1
        elif tag == "a" and self._href:
            label = " ".join("".join(self._label).split())
            if not any(link["url"] == self._href for link in self.links):
                self.links.append({"text": label[:80], "url": self._href})
            self._href = None

    def handle_data(self, data: str) -> None:
        if self._skip:
            return
        self.text.append(data)
        if self._href is not None:
            self._label.append(data)


def html_to_text(html: str) -> tuple[str, list[dict[str, str]]]:
    """Return the visible text (one line per block) and the first links of an HTML document."""
    reader = _Reader()
    reader.feed(html)
    lines = (" ".join(line.split()) for line in "".join(reader.text).split("\n"))
    return "\n".join(line for line in lines if line), reader.links[:MAX_LINKS]
