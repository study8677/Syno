from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
import unittest

from jinja2 import Environment, FileSystemLoader, select_autoescape


class HomeTimestampTest(unittest.TestCase):
    def test_utc_times_keep_the_stored_date_and_order(self):
        templates = Path(__file__).resolve().parents[1] / 'app' / 'templates'
        env = Environment(loader=FileSystemLoader(templates), autoescape=select_autoescape())
        questions = [
            SimpleNamespace(id=2, title='New', content='', created_at=datetime(2027, 1, 1, 0, 30)),
            SimpleNamespace(id=1, title='Old', content='', created_at=datetime(2026, 12, 31, 16, 30)),
        ]
        request = SimpleNamespace(query_params={})
        html = env.get_template('index.html').render(questions=questions, request=request, user=None)
        self.assertIn('<time datetime="2027-01-01T00:30:00Z">2027-01-01 00:30 UTC</time>', html)
        self.assertIn('<time datetime="2026-12-31T16:30:00Z">2026-12-31 16:30 UTC</time>', html)
        self.assertLess(html.index('/q/2'), html.index('/q/1'))
        empty = env.get_template('index.html').render(questions=[], request=request, user=None)
        self.assertIn('还没有内容，去<a class="text-brand" href="/ask">提一个问题</a>吧。', empty)
        self.assertNotIn('<time ', empty)


if __name__ == '__main__':
    unittest.main()
