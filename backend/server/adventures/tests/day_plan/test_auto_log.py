"""Fork: a trip day's place stops become visits once the day has ended, and trip-wide photos."""

import base64
from datetime import date

from django.contrib.contenttypes.models import ContentType
from django.core.files.uploadedfile import SimpleUploadedFile

from adventures.models import Collection, CollectionItineraryItem, ContentImage, Visit
from adventures.services.day_plan import convert_collection, log_ended_days
from adventures.tests.day_plan.base import DayPlanTestBase, item_url, utc
from users.models import CustomUser

PNG = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='
)


class AutoLogTests(DayPlanTestBase):
    def setUp(self):
        super().setUp()
        self.trip = self.make_trip(start=date(2026, 6, 1), end=date(2026, 6, 5))
        convert_collection(self.trip)

    def place(self, obj, day_index=None, **extra):
        payload = {'content_type': 'location', 'object_id': str(obj.id), **extra}
        if day_index is not None:
            payload['day_index'] = day_index
        response = self.client.post(item_url(self.trip), payload, format='json')
        self.assertEqual(response.status_code, 201, response.content)
        return CollectionItineraryItem.objects.get(pk=response.json()['id'])

    def test_ended_days_are_logged_with_the_stop_title(self):
        arena = self.location('Arena', self.trip)
        game = self.place(arena, 1, title='Red Wings vs Maple Leafs')
        rematch = self.place(arena, 3, title='Red Wings vs Bruins')

        # Midday on June 3: day 1 and 2 have ended, day 3 has not.
        self.assertEqual(log_ended_days(utc(2026, 6, 3, 12)), 1)

        game.refresh_from_db()
        rematch.refresh_from_db()
        visit = Visit.objects.get()
        self.assertEqual(game.logged_visit_id, visit.id)
        self.assertEqual(visit.title, 'Red Wings vs Maple Leafs')
        self.assertEqual(visit.start_date, utc(2026, 6, 1))
        self.assertIsNone(rematch.logged_visit_id)
        self.assertIsNone(rematch.auto_logged_at)

        self.assertEqual(log_ended_days(utc(2026, 6, 4, 0, 30)), 1)
        self.assertEqual(Visit.objects.filter(location=arena).count(), 2)

    def test_optional_stops_and_ideas_are_left_alone(self):
        maybe = self.place(self.location('Maybe'), 1, is_optional=True)
        idea = self.place(self.location('Idea'))
        self.assertEqual(log_ended_days(utc(2026, 7, 1)), 0)
        maybe.refresh_from_db()
        idea.refresh_from_db()
        self.assertIsNone(maybe.logged_visit_id)
        self.assertIsNone(idea.logged_visit_id)
        self.assertEqual(Visit.objects.count(), 0)

    def test_a_deleted_visit_is_not_created_again(self):
        stop = self.place(self.location('Museum', self.trip), 1)
        log_ended_days(utc(2026, 6, 2, 12))
        Visit.objects.all().delete()
        stop.refresh_from_db()
        self.assertIsNone(stop.logged_visit_id)

        self.assertEqual(log_ended_days(utc(2026, 6, 3, 12)), 0)
        self.assertEqual(Visit.objects.count(), 0)

    def test_a_stop_already_logged_keeps_its_visit(self):
        museum = self.location('Museum', self.trip)
        stop = self.place(museum, 1)
        existing = Visit.objects.create(location=museum, start_date=utc(2026, 6, 1), end_date=utc(2026, 6, 1))
        stop.logged_visit = existing
        stop.save()

        self.assertEqual(log_ended_days(utc(2026, 6, 2, 12)), 0)
        stop.refresh_from_db()
        self.assertEqual(stop.logged_visit_id, existing.id)
        self.assertIsNotNone(stop.auto_logged_at)
        self.assertEqual(Visit.objects.count(), 1)

    def test_the_day_ends_in_the_trips_timezone(self):
        self.trip.timezone = 'America/Los_Angeles'
        self.trip.save(update_fields=['timezone'])
        self.place(self.location('Pier', self.trip), 1)

        # 03:00 UTC on June 2 is still June 1 in Los Angeles.
        self.assertEqual(log_ended_days(utc(2026, 6, 2, 3)), 0)
        self.assertEqual(log_ended_days(utc(2026, 6, 2, 8)), 1)

    def test_a_trip_without_dates_is_never_logged(self):
        loose = Collection.objects.create(user=self.user, name='Loose', type='trip')
        from adventures.services.day_plan import build_days

        build_days(loose, 2)
        CollectionItineraryItem.objects.create(
            collection=loose,
            content_type=ContentType.objects.get_for_model(type(self.location('Cafe'))),
            object_id=self.location('Cafe', loose).id,
            day=self.day(loose, 1),
            order=0,
        )
        self.assertEqual(log_ended_days(utc(2030, 1, 1)), 0)


class TripPhotoTests(DayPlanTestBase):
    def setUp(self):
        super().setUp()
        self.trip = self.make_trip()
        self.member = CustomUser.objects.create_user(
            username='trip-photo-member', email='trip-photo-member@example.com', password='testpassword123'
        )
        self.stranger = CustomUser.objects.create_user(
            username='trip-photo-stranger', email='trip-photo-stranger@example.com', password='testpassword123'
        )
        self.trip.shared_with.add(self.member)

    def upload(self):
        return self.client.post(
            '/api/images/',
            {
                'content_type': 'collection',
                'object_id': str(self.trip.id),
                'image': SimpleUploadedFile('trip.png', PNG, content_type='image/png'),
            },
            format='multipart',
        )

    def test_owner_and_member_add_trip_photos(self):
        self.assertEqual(self.upload().status_code, 201)
        self.client.force_authenticate(self.member)
        response = self.upload()
        self.assertEqual(response.status_code, 201, response.content)

        images = ContentImage.objects.filter(
            content_type=ContentType.objects.get_for_model(Collection), object_id=self.trip.id
        )
        self.assertEqual(images.count(), 2)
        # A trip photo belongs to the trip's owner, as a day photo does.
        self.assertEqual({image.user_id for image in images}, {self.user.id})

        detail = self.client.get(f'/api/collections/{self.trip.id}/')
        trip_photos = [i for i in detail.json()['day_images'] if i['content_type'] == 'collection']
        self.assertEqual(len(trip_photos), 2)

    def test_a_stranger_cannot_add_one(self):
        self.client.force_authenticate(self.stranger)
        self.assertIn(self.upload().status_code, (403, 404))
