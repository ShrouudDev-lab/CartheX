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
