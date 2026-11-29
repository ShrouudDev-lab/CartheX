import base64
import json

from django.test import override_settings

from .models import Category, Listing
from .testing import PW, Base, listing, seller, user


def auth(u, pw=PW):
    return {'HTTP_AUTHORIZATION': 'Basic ' + base64.b64encode(f'{u.username}:{pw}'.encode()).decode()}


def payload(**kw):
    cat = Category.objects.get(slug='telephones')
    return {'title': 'Samsung A54', 'description': 'Comme neuf, avec boîte.', 'category': cat.pk,
            'condition': 'like_new', 'price': '900', 'city': 'Gafsa', **kw}


@override_settings(ALLOWED_HOSTS=['testserver'])
class ListingAPITests(Base):
    def setUp(self):
        self.sami = seller('sami')
        self.other = seller('leila')

    def post(self, data, **kw):
        return self.client.post('/api/listings/', json.dumps(data), content_type='application/json', **kw)

    def test_health(self):
        r = self.client.get('/api/health/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['status'], 'ok')

    def test_read_is_public_and_hides_unverified_sellers(self):
        listing(self.sami, title='Visible')
        ghost = seller('ghost', status='pending')
        listing(ghost, title='Hidden')
        titles = [x['title'] for x in self.client.get('/api/listings/').json()['results']]
        self.assertEqual(titles, ['Visible'])

    def test_create_requires_auth(self):
        self.assertEqual(self.post(payload()).status_code, 401)
        self.assertEqual(self.post(payload(), **auth(self.sami, 'wrong-password-1')).status_code, 401)

    def test_create_requires_verified_seller(self):
        buyer = user('amina')
        self.assertEqual(self.post(payload(), **auth(buyer)).status_code, 403)

    def test_create_read_update_delete(self):
        r = self.post(payload(), **auth(self.sami))
        self.assertEqual(r.status_code, 201)
        pk = r.json()['id']
        self.assertEqual(r.json()['seller'], 'sami')

        self.assertEqual(self.client.get(f'/api/listings/{pk}/').json()['title'], 'Samsung A54')

        r = self.client.patch(f'/api/listings/{pk}/', json.dumps({'price': '850'}),
                              content_type='application/json', **auth(self.sami))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()['price'], '850.000')
        self.assertEqual(r.json()['title'], 'Samsung A54')

        r = self.client.put(f'/api/listings/{pk}/', json.dumps(payload(title='Samsung A54 128Go')),
                            content_type='application/json', **auth(self.sami))
        self.assertEqual(r.json()['title'], 'Samsung A54 128Go')

        self.assertEqual(self.client.delete(f'/api/listings/{pk}/', **auth(self.sami)).status_code, 204)
        self.assertFalse(Listing.objects.filter(pk=pk).exists())

    def test_cannot_touch_someone_elses_listing(self):
        x = listing(self.sami)
        r = self.client.delete(f'/api/listings/{x.pk}/', **auth(self.other))
        self.assertEqual(r.status_code, 404)
        r = self.client.patch(f'/api/listings/{x.pk}/', json.dumps({'title': 'Hack'}),
                              content_type='application/json', **auth(self.other))
        self.assertEqual(r.status_code, 404)
        x.refresh_from_db()
        self.assertEqual(x.title, 'iPhone 12 bleu')

    def test_validation_errors(self):
        r = self.post(payload(price='-5', title=''), **auth(self.sami))
        self.assertEqual(r.status_code, 400)
        self.assertIn('price', r.json()['fields'])
        self.assertIn('title', r.json()['fields'])

    def test_reserved_listing_cannot_be_changed(self):
        x = listing(self.sami, status=Listing.Status.RESERVED)
        r = self.client.patch(f'/api/listings/{x.pk}/', json.dumps({'price': '1'}),
                              content_type='application/json', **auth(self.sami))
        self.assertEqual(r.status_code, 409)

    def test_me(self):
        self.assertEqual(self.client.get('/api/me/').status_code, 401)
        r = self.client.get('/api/me/', **auth(self.sami))
        self.assertEqual(r.json(), {'username': 'sami', 'is_verified_seller': True})

    def test_search_and_category_filter(self):
        phone = listing(self.sami, title='Nokia bleu')
        listing(self.sami, title='Table en bois')
        titles = [x['title'] for x in self.client.get('/api/listings/', {'q': 'nokia'}).json()['results']]
        self.assertEqual(titles, ['Nokia bleu'])
        results = self.client.get('/api/listings/', {'category': phone.category_id + 1}).json()['results']
        self.assertEqual(results, [])

    def test_categories_lists_form_choices(self):
        data = self.client.get('/api/categories/').json()
        self.assertTrue(data['results'])
        self.assertIn('Gafsa', data['cities'])
        self.assertIn('like_new', [c['value'] for c in data['conditions']])

    def test_unknown_listing_is_404(self):
        r = self.client.get('/api/listings/999999/')
        self.assertEqual(r.status_code, 404)
        self.assertIn('error', r.json())

    def test_body_must_be_a_json_object(self):
        for body in ('not json', '[1, 2]'):
            r = self.client.post('/api/listings/', body, content_type='application/json', **auth(self.sami))
            self.assertEqual(r.status_code, 400, body)

    def test_malformed_basic_header_is_401(self):
        r = self.client.get('/api/me/', HTTP_AUTHORIZATION='Basic not-base64!')
        self.assertEqual(r.status_code, 401)

    def test_unsupported_method_is_405(self):
        self.assertEqual(self.client.delete('/api/listings/').status_code, 405)

    def test_daily_listing_limit(self):
        for i in range(20):
            listing(self.sami, title=f'Article {i}')
        self.assertEqual(self.post(payload(), **auth(self.sami)).status_code, 429)
