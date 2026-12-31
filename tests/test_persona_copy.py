"""Offline gallery copy regression test. Requires Jinja2 and Node.js."""

import json
import subprocess
import unittest
from html.parser import HTMLParser
from pathlib import Path

from jinja2 import ChoiceLoader, DictLoader, Environment, FileSystemLoader


class CopyButtons(HTMLParser):
    def __init__(self):
        super().__init__()
        self.buttons = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "button" and "data-t" in attrs:
            self.buttons.append([attrs["onclick"], attrs["data-t"]])


class PersonaCopyTest(unittest.TestCase):
    def test_copy_preserves_displayed_line_breaks(self):
        prompts = [
            "One line",
            "First paragraph\n\nSecond paragraph",
            "a\n\n\nb",
            "a\r\nb",
            "literal \\n and real\nnewline",
            """引号 " ' <tag> &amp;""",
        ]
        templates = Path(__file__).resolve().parents[1] / "app" / "templates"
        env = Environment(autoescape=True, loader=ChoiceLoader([
            DictLoader({"base.html": "{% block content %}{% endblock %}"}),
            FileSystemLoader(templates),
        ]))
        html = env.get_template("personas_index.html").render(
            items=[{"prompt": prompt} for prompt in prompts]
        )
        parser = CopyButtons()
        # HTML input preprocessing normalizes CRLF before parsing attributes.
        parser.feed(html.replace("\r\n", "\n").replace("\r", "\n"))
        script = """
            const writes = [];
            const navigator = {clipboard: {writeText: text => writes.push(text)}};
            for (const [handler, t] of JSON.parse(require('fs').readFileSync(0, 'utf8'))) {
                new Function('navigator', handler).call({dataset: {t}}, navigator);
            }
            process.stdout.write(JSON.stringify(writes));
        """
        copied = subprocess.check_output(
            ["node", "-e", script], input=json.dumps(parser.buttons), text=True
        )
        self.assertEqual(json.loads(copied), [p.replace("\r\n", "\n") for p in prompts])
