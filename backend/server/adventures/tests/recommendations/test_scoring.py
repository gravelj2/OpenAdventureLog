from django.test import SimpleTestCase

from adventures.services.recommendations.scoring import score_place

R = 5000


class ScoringTests(SimpleTestCase):
    def place(self, **extra):
        place = {'distance_km': 1.0, 'address': 'a', 'opening_hours': ['x']}
        place.update(extra)
        return place

    def test_notable_place_scores_higher(self):
        self.assertGreater(score_place(self.place(wikidata='Q1'), R), score_place(self.place(), R))

    def test_more_detail_scores_higher(self):
        detailed = self.place(website='w', photos=['p'], cuisine='thai', description='d')
        self.assertGreater(score_place(detailed, R), score_place(self.place(), R))

    def test_closer_scores_higher_and_decays_smoothly(self):
        near, mid, far = (score_place(self.place(distance_km=d), R) for d in (0.2, 2.5, 4.9))
        self.assertGreater(near, mid)
        self.assertGreater(mid, far)

    def test_unknown_distance_scores_mid_range(self):
        self.assertEqual(score_place({'distance_km': None}, R), 15.0)

    def test_score_is_bounded(self):
        best = self.place(wikidata='Q1', website='w', photos=['p'], stars='4', distance_km=0, description='d',
                          phone_number='1')
        self.assertLessEqual(score_place(best, R), 100)
        self.assertGreaterEqual(score_place({}, R), 0)
