from rest_framework.test import APITestCase

from users.models import CustomUser


class MapLinkTemplateTests(APITestCase):
    """The account's "open in map app" link (fork)."""

    def setUp(self):
        self.user = CustomUser.objects.create_user(
            username='traveler', email='traveler@example.com', password='testpassword'
        )
        self.client.force_authenticate(self.user)

    def patch(self, value):
        return self.client.patch('/api/account/', {'map_link_template': value}, format='json')

    def test_defaults_to_none_and_is_returned(self):
        response = self.client.get('/api/account/')
        self.assertEqual(response.status_code, 200)
        self.assertIn('map_link_template', response.json()['user'])
        self.assertIsNone(response.json()['user']['map_link_template'])

    def test_an_app_scheme_template_is_saved(self):
        template = 'om://map?v=1&ll={lat},{lon}&n={name}'
        response = self.patch(f'  {template} ')
        self.assertEqual(response.status_code, 200, response.content)
        self.user.refresh_from_db()
        self.assertEqual(self.user.map_link_template, template)

    def test_blank_clears_it(self):
        self.user.map_link_template = 'geo:{lat},{lon}'
        self.user.save()
        for value in ('', '   ', None):
            response = self.patch(value)
            self.assertEqual(response.status_code, 200, response.content)
            self.user.refresh_from_db()
            self.assertIsNone(self.user.map_link_template)

    def test_rejects_links_that_are_not_map_links(self):
        for value in (
            'javascript:alert({lat},{lon})',
            'JavaScript:void({lat}{lon})',
            'data:text/html,{lat}{lon}',
            'www.example.com/?q={lat},{lon}',
            'https://example.com/?q={lat}',
            'https://example.com/?q={lat}, {lon}',
            'om://map?ll={lat},{lon} https://example.com/?q={lat}',
        ):
            with self.subTest(value=value):
                self.assertEqual(self.patch(value).status_code, 400)
        self.user.refresh_from_db()
        self.assertIsNone(self.user.map_link_template)

    def test_several_apps_are_saved_in_order_without_repeats(self):
        organic = 'om://map?v=1&ll={lat},{lon}&n={name}'
        transit = 'transit://directions?to={lat},{lon}'
        response = self.patch(f' {organic}\n{transit}  {organic} ')
        self.assertEqual(response.status_code, 200, response.content)
        self.user.refresh_from_db()
        self.assertEqual(self.user.map_link_template, f'{organic} {transit}')

    def test_at_most_four_apps(self):
        links = ' '.join(f'geo:{{lat}},{{lon}}?z={n}' for n in range(5))
        self.assertEqual(self.patch(links).status_code, 400)
