from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from adventures.models import Location, Visit
from users.models import CustomUser


class VisitTitleTests(APITestCase):
    """A visit can say what it was (fork), so one place can hold two events on one day."""

    def setUp(self):
        self.owner = CustomUser.objects.create_user(
            username='titled', email='titled@example.com', password='testpassword123'
        )
        self.location = Location.objects.create(user=self.owner, name='Old Town')
        self.client.force_authenticate(user=self.owner)
        self.day = timezone.now().replace(hour=12, minute=0, second=0, microsecond=0)

    def test_two_titled_visits_on_one_day_are_kept_apart(self):
        visits = [
            {'title': 'Lunch', 'start_date': self.day.isoformat(), 'end_date': self.day.isoformat()},
            {
                'title': 'Evening walk',
                'start_date': (self.day + timedelta(hours=6)).isoformat(),
                'end_date': (self.day + timedelta(hours=7)).isoformat(),
            },
        ]
        response = self.client.patch(f'/api/locations/{self.location.id}/', {'visits': visits}, format='json')

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(sorted(v['title'] for v in response.json()['visits']), ['Evening walk', 'Lunch'])
        self.assertEqual(
            sorted(Visit.objects.filter(location=self.location).values_list('title', flat=True)),
            ['Evening walk', 'Lunch'],
        )

    def test_title_is_optional_and_editable(self):
        visit = Visit.objects.create(location=self.location, start_date=self.day, end_date=self.day)
        self.assertIsNone(visit.title)

        response = self.client.patch(f'/api/visits/{visit.id}/', {'title': 'Market'}, format='json')

        self.assertEqual(response.status_code, 200, response.content)
        visit.refresh_from_db()
        self.assertEqual(visit.title, 'Market')
