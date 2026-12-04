from django.test import SimpleTestCase

from main.cookie_domain import cookie_domain


class CookieDomainTests(SimpleTestCase):
    def test_tailscale_names_keep_the_tailnet(self):
        # ts.net is a public suffix; a cookie on .ts.net is rejected by browsers.
        self.assertEqual(cookie_domain('openadventurelog.mytailnet.ts.net'), '.mytailnet.ts.net')

    def test_ordinary_and_multi_part_suffixes(self):
        self.assertEqual(cookie_domain('app.example.com'), '.example.com')
        self.assertEqual(cookie_domain('a.b.example.co.uk'), '.example.co.uk')

    def test_host_only_where_no_parent_domain_fits(self):
        for host in ('localhost', '192.168.1.20', 'ts.net', '', None):
            self.assertIsNone(cookie_domain(host))
