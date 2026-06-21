import unittest

from backend_app.utils import html_escape, html_escape_br


class HtmlEscapeTests(unittest.TestCase):
    def test_html_escape_escapes_control_chars(self):
        value = '<script>alert("x")</script> & \'test\''

        self.assertEqual(
            html_escape(value),
            '&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &#x27;test&#x27;',
        )

    def test_html_escape_br_preserves_line_breaks_only_as_br(self):
        value = 'Linea 1\n<script>alert("x")</script>'

        self.assertEqual(
            html_escape_br(value),
            'Linea 1<br>&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;',
        )

    def test_html_escape_handles_none_as_empty_text(self):
        self.assertEqual(html_escape(None), "")


if __name__ == '__main__':
    unittest.main()
