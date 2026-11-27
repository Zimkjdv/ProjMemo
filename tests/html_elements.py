"""Collect HTML start tags and their attributes for UI assertions."""

from html.parser import HTMLParser


class HtmlElements(HTMLParser):
    def __init__(self, html: str):
        super().__init__()
        self.elements = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))
