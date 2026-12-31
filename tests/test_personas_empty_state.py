from pathlib import Path
from types import SimpleNamespace
import unittest

from jinja2 import Environment, FileSystemLoader, select_autoescape


class PersonaGalleryEmptyStateTest(unittest.TestCase):
    template = Environment(
        loader=FileSystemLoader(Path(__file__).resolve().parents[1] / "app" / "templates"),
        autoescape=select_autoescape(),
    ).get_template("personas_index.html")

    def render(self, *, q="", mine=False, items=(), sort="new"):
        return self.template.render(
            q=q,
            mine=mine,
            items=items,
            sort=sort,
            user=None,
            request=SimpleNamespace(query_params={"sort": sort}),
        )

    def test_unfiltered_empty_gallery_invites_people_to_share(self):
        html = self.render()
        self.assertIn("还没有公开人格", html)
        self.assertNotIn("清除筛选", html)

    def test_active_filters_with_no_matches_can_be_cleared_without_changing_sort(self):
        for q, mine in (("invented query", False), ("", True), ("invented query", True)):
            for sort in ("hot", "new"):
                with self.subTest(q=q, mine=mine, sort=sort):
                    html = self.render(q=q, mine=mine, sort=sort)
                    self.assertIn("没有符合当前筛选条件的人格", html)
                    self.assertIn(f'href="/personas?sort={sort}" class="text-brand underline">清除筛选', html)
                    self.assertNotIn("还没有公开人格", html)

    def test_a_matching_persona_is_still_rendered(self):
        html = self.render(
            q="Traveler",
            mine=True,
            items=[{"id": 1, "name": "Traveler", "prompt": "Synthetic prompt"}],
        )
        self.assertIn("Synthetic prompt", html)
        self.assertNotIn("清除筛选", html)
        self.assertNotIn("还没有公开人格", html)
