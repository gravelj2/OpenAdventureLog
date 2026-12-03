"""A place on the trip plan can have its own title and cost (fork, Phase 3)."""

from datetime import date
from decimal import Decimal

from djmoney.money import Money

from adventures.models import Collection, CollectionItineraryItem, Location, Lodging, Note, Visit
from adventures.services.day_plan import convert_collection

from .base import DayPlanTestBase, item_url, plan_request, utc


class _TripWithCafe(DayPlanTestBase):
    def setUp(self):
        super().setUp()
        self.trip = self.make_trip()
        convert_collection(self.trip)
        self.cafe = Location.objects.create(user=self.user, name='Café de Flore')
        self.cafe.collections.add(self.trip)

    def place(self, obj, kind, day_index=2, **extra):
        payload = {'content_type': kind, 'object_id': str(obj.id), 'day_index': day_index, **extra}
        return self.client.post(item_url(self.trip), payload, format='json')


class PlacementTitlePriceTests(_TripWithCafe):
    def test_placing_a_place_with_a_title_and_a_euro_cost(self):
        response = self.place(self.cafe, 'location', title='  Breakfast ', price='18.50', price_currency='EUR')

        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual((body['title'], body['price'], body['price_currency']), ('Breakfast', '18.50', 'EUR'))
        row = CollectionItineraryItem.objects.get(pk=body['id'])
        self.assertEqual(row.price, Money(Decimal('18.50'), 'EUR'))

    def test_one_place_twice_on_a_day_with_different_titles(self):
        self.place(self.cafe, 'location', title='Breakfast')
        self.place(self.cafe, 'location', title='Late drink')
        titles = sorted(
            CollectionItineraryItem.objects.filter(collection=self.trip, object_id=self.cafe.id)
            .values_list('title', flat=True)
        )
        self.assertEqual(titles, ['Breakfast', 'Late drink'])

    def test_editing_and_clearing_the_title_and_cost(self):
        row_id = self.place(self.cafe, 'location').json()['id']

        response = self.client.patch(
            item_url(self.trip, row_id), {'title': 'Dinner', 'price': '42', 'price_currency': 'EUR'}, format='json'
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual((response.json()['title'], response.json()['price']), ('Dinner', '42.00'))

        response = self.client.patch(item_url(self.trip, row_id), {'title': '', 'price': None}, format='json')
        self.assertEqual(response.status_code, 200, response.content)
        row = CollectionItineraryItem.objects.get(pk=row_id)
        self.assertIsNone(row.title)
        self.assertIsNone(row.price)

    def test_only_places_take_a_title_or_cost(self):
        hotel = Lodging.objects.create(user=self.user, name='Hotel', collection=self.trip)
        note = Note.objects.create(user=self.user, name='Packing', collection=self.trip)

        self.assertEqual(self.place(hotel, 'lodging', price='100').status_code, 400)
        self.assertFalse(CollectionItineraryItem.objects.filter(object_id=hotel.id).exists())
        note_row = self.place(note, 'note', title='Pack').status_code
        self.assertEqual(note_row, 400)

        row_id = self.place(hotel, 'lodging').json()['id']
        response = self.client.patch(item_url(self.trip, row_id), {'title': 'Hotel night'}, format='json')
        self.assertEqual(response.status_code, 400)

    def test_duplicating_a_day_keeps_titles_and_costs(self):
        self.place(self.cafe, 'location', title='Breakfast', price='18.50', price_currency='EUR')
        day = self.trip.itinerary_days.get(index=2)

        response = plan_request(self.client, self.trip, 'days/duplicate', {'day': str(day.id)})

        self.assertEqual(response.status_code, 201, response.content)
        copy = CollectionItineraryItem.objects.get(collection=self.trip, object_id=self.cafe.id, day__index=3)
        self.assertEqual((copy.title, copy.price), ('Breakfast', Money(Decimal('18.50'), 'EUR')))

    def test_a_negative_cost_is_refused(self):
        self.assertEqual(self.place(self.cafe, 'location', price='-1').status_code, 400)


class DatedTripTitlePriceTests(DayPlanTestBase):
    """Trips still keyed by calendar date (not converted to a day plan)."""

    def test_a_dated_row_takes_a_title_and_cost(self):
        trip = Collection.objects.create(
            user=self.user, name='Old trip', start_date=date(2026, 6, 1), end_date=date(2026, 6, 3)
        )
        museum = Location.objects.create(user=self.user, name='Louvre')
        museum.collections.add(trip)
        response = self.client.post(
            item_url(trip),
            {
                'content_type': 'location', 'object_id': str(museum.id), 'date': '2026-06-02',
                'title': 'Morning visit', 'price': '22', 'price_currency': 'EUR',
            },
            format='json',
        )
        self.assertEqual(response.status_code, 201, response.content)
        row = CollectionItineraryItem.objects.get(pk=response.json()['id'])
        self.assertEqual((row.title, row.price), ('Morning visit', Money(Decimal('22'), 'EUR')))


class LoggingTitledStopsTests(_TripWithCafe):
    """Logging stops as visits: a titled stop is its own event (fork)."""

    def log(self, row_id):
        return self.client.post(item_url(self.trip, row_id, 'log-visit'), {}, format='json')

    def test_two_titled_stops_at_one_place_on_one_day_log_two_visits(self):
        breakfast = self.place(self.cafe, 'location', title='Breakfast').json()['id']
        drink = self.place(self.cafe, 'location', title='Late drink').json()['id']

        self.assertEqual(self.log(breakfast).status_code, 201)
        self.assertEqual(self.log(drink).status_code, 201)

        visits = Visit.objects.filter(location=self.cafe)
        self.assertEqual(sorted(visits.values_list('title', flat=True)), ['Breakfast', 'Late drink'])
        rows = CollectionItineraryItem.objects.filter(pk__in=[breakfast, drink])
        self.assertEqual(len({row.logged_visit_id for row in rows}), 2)

    def test_an_untitled_visit_that_day_is_reused_and_named(self):
        Visit.objects.create(location=self.cafe, start_date=utc(2026, 6, 2), end_date=utc(2026, 6, 2))
        row = self.place(self.cafe, 'location', title='Breakfast').json()['id']

        response = self.log(row)

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(list(Visit.objects.filter(location=self.cafe).values_list('title', flat=True)), ['Breakfast'])

    def test_the_same_title_is_reused_and_untitled_stops_behave_as_before(self):
        Visit.objects.create(
            location=self.cafe, title='Breakfast', start_date=utc(2026, 6, 2), end_date=utc(2026, 6, 2)
        )
        titled = self.place(self.cafe, 'location', title='breakfast ').json()['id']
        untitled = self.place(self.cafe, 'location').json()['id']

        self.assertEqual(self.log(titled).status_code, 200)
        self.assertEqual(self.log(untitled).status_code, 200)
        self.assertEqual(Visit.objects.filter(location=self.cafe).count(), 1)
