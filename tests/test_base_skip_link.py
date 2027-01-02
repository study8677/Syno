import re
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
import unittest

from jinja2 import Environment, FileSystemLoader, select_autoescape


TEMPLATES_DIR = Path(__file__).resolve().parents[1] / 'app' / 'templates'
SKIP_LINK_TEXT = '跳转到主要内容'


class PageProbe(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
        self.focusable = []
        self.ids = []
        self.mains = []
        self.all_attrs = []
        self.styles = []
        self._closed_details = 0
        self._in_style = False
        self._open_link = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        self.all_attrs.append((tag, attr))
        if attr.get('id') is not None:
            self.ids.append(attr['id'])
        if tag == 'main':
            self.mains.append(attr)
        if tag == 'a':
            self._open_link = [attr.get('href', ''), []]
        if tag == 'style':
            self._in_style = True

        tabindex = attr.get('tabindex')
        negative_tabindex = False
        if tabindex is not None:
            try:
                negative_tabindex = int(tabindex) < 0
            except ValueError:
                negative_tabindex = True
        tag_focusable = tag in {'a', 'button', 'input', 'select', 'textarea', 'summary'}
        has_href = tag != 'a' or bool(attr.get('href'))
        in_closed_details = self._closed_details > 0 and tag != 'summary'
        if (
            (tag_focusable or tabindex is not None)
            and has_href
            and not negative_tabindex
            and not in_closed_details
            and attr.get('type') != 'hidden'
        ):
            self.focusable.append((tag, attr))

        if tag == 'details' and 'open' not in attr:
            self._closed_details += 1

    def handle_endtag(self, tag):
        if tag == 'a' and self._open_link is not None:
            self.links.append((self._open_link[0], ''.join(self._open_link[1]).strip()))
            self._open_link = None
        elif tag == 'details' and self._closed_details > 0:
            self._closed_details -= 1
        elif tag == 'style':
            self._in_style = False

    def handle_data(self, data):
        if self._open_link is not None:
            self._open_link[1].append(data)
        if self._in_style:
            self.styles.append(data)


def make_env():
    return Environment(
        loader=FileSystemLoader(str(TEMPLATES_DIR)),
        autoescape=select_autoescape(),
    )


def render_base(env, user=None):
    return env.get_template('base.html').render(
        user=user,
        request=SimpleNamespace(query_params={}),
    )


def probe_html(html):
    probe = PageProbe()
    probe.feed(html)
    probe.close()
    return probe


def css_rule(css, selector):
    match = re.search(re.escape(selector) + r'\s*\{([^}]*)\}', css)
    if match is None:
        raise AssertionError(f'Missing CSS rule for {selector}')
    return match.group(1)


class SkipLinkTest(unittest.TestCase):
    def setUp(self):
        self.env = make_env()

    def test_skip_link_is_first_tab_stop_anonymous_and_logged_in(self):
        for user in (None, SimpleNamespace(username='alice')):
            with self.subTest(anonymous=user is None):
                html = render_base(self.env, user=user)
                probe = probe_html(html)
                self.assertTrue(probe.focusable, 'expected focusable controls in page')
                first_tag, first_attr = probe.focusable[0]
                self.assertEqual(first_tag, 'a')
                self.assertEqual(first_attr.get('href'), '#main-content')
                self.assertIn('skip-link', first_attr.get('class', ''))
                self.assertEqual(probe.links[0], ('#main-content', SKIP_LINK_TEXT))
                self.assertLess(html.index('href="#main-content"'), html.index('<header'))
                self.assertLess(html.index('href="#main-content"'), html.index('<nav'))
                self.assertLess(html.index('href="#main-content"'), html.index('<input'))

    def test_main_target_is_unique_and_programmatically_focusable(self):
        for user in (None, SimpleNamespace(username='alice')):
            with self.subTest(anonymous=user is None):
                html = render_base(self.env, user=user)
                probe = probe_html(html)
                self.assertEqual(probe.ids.count('main-content'), 1)
                self.assertEqual(len(probe.ids), len(set(probe.ids)))
                self.assertEqual(len(probe.mains), 1)
                main = probe.mains[0]
                self.assertEqual(main.get('id'), 'main-content')
                self.assertEqual(main.get('tabindex'), '-1')
                self.assertEqual(
                    main.get('class'),
                    'mx-auto container-narrow px-4 py-6 grid grid-cols-12 gap-6',
                )
                self.assertLess(html.index('<main'), html.index('</main>'))

    def test_child_templates_keep_one_main_wrapping_block_content(self):
        cases = [
            ('index.html', {'questions': [], 'request': SimpleNamespace(query_params={'sort': 'hot'})}, None),
            ('index.html', {'questions': [], 'request': SimpleNamespace(query_params={'sort': 'new'})}, SimpleNamespace(username='alice')),
            ('login.html', {'request': SimpleNamespace(query_params={})}, None),
            ('login.html', {'request': SimpleNamespace(query_params={})}, SimpleNamespace(username='alice')),
        ]
        for name, ctx, user in cases:
            with self.subTest(template=name, anonymous=user is None):
                html = self.env.get_template(name).render(**ctx, user=user)
                probe = probe_html(html)
                self.assertEqual(probe.ids.count('main-content'), 1)
                self.assertEqual(len(probe.ids), len(set(probe.ids)))
                self.assertEqual(probe.focusable[0][1].get('href'), '#main-content')

        custom = self.env.from_string(
            '{% extends "base.html" %}'
            '{% block content %}<p id="inner-marker">你好</p>{% endblock %}'
        ).render(user=None, request=SimpleNamespace(query_params={}))
        self.assertIn('id="inner-marker"', custom)
        self.assertLess(custom.index('<main'), custom.index('id="inner-marker"'))
        self.assertLess(custom.index('id="inner-marker"'), custom.index('</main>'))

    def test_markup_like_username_cannot_inject_duplicate_target_or_autofocus(self):
        username = '用户" autofocus id="main-content'
        html = render_base(self.env, user=SimpleNamespace(username=username))
        probe = probe_html(html)
        self.assertEqual(probe.ids.count('main-content'), 1)
        self.assertEqual(html.count('id="main-content"'), 1)
        self.assertFalse(any('autofocus' in attr for _, attr in probe.all_attrs))
        self.assertEqual(probe.focusable[0][1].get('href'), '#main-content')

    def test_focus_visible_styling_and_sticky_header_clearance(self):
        html = render_base(self.env, user=None)
        probe = probe_html(html)
        css = '\n'.join(probe.styles)

        base_rule = css_rule(css, '.skip-link')
        self.assertIn('position: absolute', base_rule)
        self.assertRegex(base_rule, r'transform:\s*translateY\(\s*-')
        self.assertRegex(base_rule, r'left:\s*(?!-)')

        z_match = re.search(r'z-index:\s*(\d+)', base_rule)
        self.assertIsNotNone(z_match)
        self.assertGreaterEqual(int(z_match.group(1)), 40)

        focus_rule = css_rule(css, '.skip-link:focus')
        self.assertTrue(
            re.search(r'transform:\s*translateY\(0\)', focus_rule)
            or re.search(r'transform:\s*none', focus_rule),
            f'unexpected focus rule: {focus_rule}',
        )

        main_rule = css_rule(css, '#main-content')
        margin_match = re.search(r'scroll-margin-top:\s*([0-9.]+)rem', main_rule)
        self.assertIsNotNone(margin_match)
        # The two-row sticky header measures 128–130px tall in Chromium.
        self.assertGreaterEqual(float(margin_match.group(1)), 8.2)
        self.assertNotIn('outline:none', main_rule.replace(' ', ''))

    def test_existing_navigation_and_sticky_header_preserved(self):
        anon_links = [
            ('/', 'Syno'),
            ('/ask', '提问'),
            ('/ai', 'AI'),
            ('/personas', '人格广场'),
            ('/me/personas', '我的人格'),
            ('/login', '登录'),
            ('/signup', '注册'),
            ('/?sort=hot', '热度'),
            ('/?sort=new', '最新'),
        ]
        anon_html = render_base(self.env, user=None)
        anon_probe = probe_html(anon_html)
        self.assertEqual(anon_probe.links[1:], anon_links)
        self.assertIn('<header class="border-b bg-white sticky top-0 z-30">', anon_html)
        self.assertIn('<form action="/" method="get" class="hidden md:block">', anon_html)

        auth_html = render_base(self.env, user=SimpleNamespace(username='alice'))
        auth_probe = probe_html(auth_html)
        self.assertEqual(
            auth_probe.links[1:],
            anon_links[:5] + [('/admin', '管理')] + anon_links[7:],
        )
        self.assertIn('<form method="post" action="/logout" class="inline">', auth_html)
        self.assertIn('@alice', auth_html)


if __name__ == '__main__':
    unittest.main()
