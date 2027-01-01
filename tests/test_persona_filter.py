import unittest
from html.parser import HTMLParser
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined


class GalleryMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_filter = False
        self.forms = []
        self.controls = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'form':
            self.in_filter = attrs.get('action') == '/personas'
            if self.in_filter:
                self.forms.append(attrs)
        if self.in_filter and tag in ('input', 'button', 'label'):
            self.controls.append((tag, attrs))

    def handle_endtag(self, tag):
        if tag == 'form':
            self.in_filter = False


class PersonaFilterTest(unittest.TestCase):
    def test_responsive_form_preserves_query_state(self):
        directory = Path(__file__).resolve().parents[1] / 'app' / 'templates'
        env = Environment(loader=FileSystemLoader(directory), autoescape=True,
                          undefined=StrictUndefined)
        template = env.get_template('personas_index.html')
        query = 'A&B + "名字"'
        for user, mine, sort in [(None, False, 'hot'), ({'username': 'test'}, True, 'new')]:
            with self.subTest(user=user, mine=mine, sort=sort):
                page = GalleryMarkup()
                page.feed(template.render(user=user, mine=mine, q=query, sort=sort,
                                          request={'query_params': {}}, items=[]))
                form, = page.forms
                self.assertEqual(form['method'], 'get')
                classes = form['class'].split()
                self.assertNotIn('hidden', classes)
                self.assertTrue({'flex', 'flex-wrap', 'md:flex-nowrap'} <= set(classes))
                sort_input, search, label, checkbox, submit = page.controls
                self.assertEqual(sort_input, ('input', {'type': 'hidden', 'name': 'sort', 'value': sort}))
                self.assertEqual(search[0], 'input')
                self.assertEqual(search[1]['name'], 'q')
                self.assertEqual(search[1]['value'], query)
                self.assertTrue(search[1]['aria-label'])
                self.assertTrue({'w-full', 'md:w-56'} <= set(search[1]['class'].split()))
                self.assertEqual(label[0], 'label')
                self.assertEqual(checkbox[0], 'input')
                self.assertEqual(checkbox[1]['type'], 'checkbox')
                self.assertEqual(checkbox[1]['name'], 'mine')
                self.assertEqual(checkbox[1]['value'], '1')
                self.assertEqual('checked' in checkbox[1], mine)
                self.assertEqual(submit[0], 'button')
                self.assertEqual(submit[1]['type'], 'submit')
                for _, control in (search, checkbox, submit):
                    self.assertNotIn('disabled', control)
                    self.assertNotIn('tabindex', control)
