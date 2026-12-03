"""Linking a stop on the plan to a visit that already exists (fork, Phase 3)."""

from adventures.models import Activity, CollectionItineraryItem, Location, Visit
from adventures.services.day_plan import convert_collection
from users.models import CustomUser

from .base import DayPlanTestBase, item_url, utc


class LinkVisitTests(DayPlanTestBase):
    def setUp(self):
        super().setUp()
        self.trip = self.make_trip()
        convert_collection(self.trip)
        self.cafe = Location.objects.create(user=self.user, name='Café')
        self.cafe.collections.add(self.trip)
        self.visit = Visit.objects.create(
            location=self.cafe, title='Lunch', start_date=utc(2026, 6, 2), end_date=utc(2026, 6, 2)
        )
        self.row = self.client.post(
            item_url(self.trip), {'content_type': 'location', 'object_id': str(self.cafe.id), 'day_index': 2},
            format='json',
        ).json()['id']

    def patch(self, **body):
        return self.client.patch(item_url(self.trip, self.row), body, format='json')

    def test_linking_and_unlinking_a_visit(self):
        response = self.patch(logged_visit=str(self.visit.id))
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()['logged_visit'], str(self.visit.id))

        response = self.patch(logged_visit=None)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIsNone(CollectionItineraryItem.objects.get(pk=self.row).logged_visit)
        self.assertTrue(Visit.objects.filter(pk=self.visit.pk).exists())

    def test_only_a_visit_to_this_place(self):
        other = Location.objects.create(user=self.user, name='Museum')
        elsewhere = Visit.objects.create(location=other, start_date=utc(2026, 6, 2), end_date=utc(2026, 6, 2))
        self.assertEqual(self.patch(logged_visit=str(elsewhere.id)).status_code, 400)
        self.assertEqual(self.patch(logged_visit='00000000-0000-0000-0000-000000000000').status_code, 400)

    def test_someone_elses_visit_cannot_be_linked(self):
        stranger = CustomUser.objects.create_user(username='s', email='s@example.com', password='x')
        theirs = Location.objects.create(user=stranger, name='Their café')
        their_visit = Visit.objects.create(location=theirs, start_date=utc(2026, 6, 2), end_date=utc(2026, 6, 2))
        row = CollectionItineraryItem.objects.get(pk=self.row)
        row.object_id = theirs.id
        row.save()
        self.assertIn(self.patch(logged_visit=str(their_visit.id)).status_code, (403, 404))

    def test_placing_a_visit_places_its_place_linked_to_it(self):
        response = self.client.post(
            item_url(self.trip), {'content_type': 'visit', 'object_id': str(self.visit.id), 'day_index': 3},
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(response.json()['object_id'], str(self.cafe.id))
        self.assertEqual(response.json()['logged_visit'], str(self.visit.id))

    def test_deleting_a_stop_with_its_visit_keeps_a_visit_that_holds_more(self):
        self.patch(logged_visit=str(self.visit.id))
        Activity.objects.create(user=self.user, visit=self.visit, name='Walk')

        response = self.client.delete(item_url(self.trip, self.row) + '?confirm_delete_visits=true')

        self.assertEqual(response.status_code, 204)
        self.assertTrue(Visit.objects.filter(pk=self.visit.pk).exists())

    def test_deleting_a_stop_with_its_visit_keeps_a_visit_another_stop_links(self):
        self.patch(logged_visit=str(self.visit.id))
        other_row = self.client.post(
            item_url(self.trip), {'content_type': 'visit', 'object_id': str(self.visit.id), 'day_index': 3},
            format='json',
        ).json()['id']

        self.client.delete(item_url(self.trip, self.row) + '?confirm_delete_visits=true')
        self.assertTrue(Visit.objects.filter(pk=self.visit.pk).exists())

        self.client.delete(item_url(self.trip, other_row) + '?confirm_delete_visits=true')
        self.assertFalse(Visit.objects.filter(pk=self.visit.pk).exists())
