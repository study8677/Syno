import unittest
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from jinja2 import Environment, FileSystemLoader


class PersonaLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.queries = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        url = urlsplit(dict(attrs).get("href") or "")
        query = parse_qs(url.query)
        if url.path == "/personas" and "sort" in query:
            self.queries.append(query)


class PersonaSortTests(unittest.TestCase):
    def test_sort_links_preserve_search_and_filter(self):
        templates = Path(__file__).resolve().parents[1] / "app" / "templates"
        env = Environment(loader=FileSystemLoader(templates), autoescape=True)
        template = env.get_template("personas_index.html")
        for term in ("C++", "R&D", "two words", "工程师"):
            for mine in (False, True):
                with self.subTest(term=term, mine=mine):
                    links = PersonaLinks()
                    links.feed(template.render(
                        request=SimpleNamespace(query_params={}),
                        user=None, items=[], q=term, mine=mine, sort="hot",
                    ))
                    expected = {"q": [term]}
                    if mine:
                        expected["mine"] = ["1"]
                    self.assertCountEqual(
                        links.queries,
                        [dict(expected, sort=[order]) for order in ("hot", "new")],
                    )


if __name__ == "__main__":
    unittest.main()
