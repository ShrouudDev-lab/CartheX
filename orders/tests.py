from django.db import IntegrityError, transaction
from django.urls import reverse

from accounts.models import User
from listings.models import Listing
from listings.testing import Base, listing, seller, user

from .models import Order, OrderEvent, Review

ADDRESS = {'full_name': 'Amina Ben Salah', 'city': 'Gafsa', 'address': '12 rue de la République', 'note': ''}


class ReserveTests(Base):
    def setUp(self):
        self.s = seller()
        self.x = listing(self.s)

    def reserve(self, who, x=None):
        self.login(who)
        return self.client.post(reverse('orders:reserve', args=[(x or self.x).pk]), ADDRESS)

    def test_reserve_holds_the_single_unit(self):
        a = user('amina')
        r = self.reserve(a)
        o = Order.objects.get()
        self.assertRedirects(r, o.get_absolute_url())
        self.x.refresh_from_db()
        self.assertEqual((o.status, o.price, o.phone, self.x.status), ('pending', self.x.price, a.phone, 'reserved'))
        self.reserve(user('youssef'))
        self.assertEqual(Order.objects.count(), 1)

    def test_rm01_verified_phone_required(self):
        self.reserve(user('nophone', verified=False))
        self.assertFalse(Order.objects.exists())

    def test_cannot_buy_own_listing(self):
        self.reserve(self.s)
        self.assertFalse(Order.objects.exists())

    def test_open_order_limit(self):
        a = user('amina')
        others = [listing(self.s, f'Article {i}') for i in range(3)]
        with self.settings(ORDER_MAX_OPEN_PER_BUYER=2):
            for x in others:
                self.reserve(a, x)
        self.assertEqual(Order.objects.filter(buyer=a).count(), 2)

    def test_database_refuses_two_open_orders(self):
        a, b = user('a1'), user('b1')
        Order.objects.create(listing=self.x, buyer=a, seller=self.s, title='t', price=1, full_name='A', phone=a.phone, city='Gafsa', address='x')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Order.objects.create(listing=self.x, buyer=b, seller=self.s, title='t', price=1, full_name='B', phone=b.phone, city='Gafsa', address='x')


class FlowTests(Base):
    def setUp(self):
        self.s = seller()
        self.x = listing(self.s)
        self.buyer = user('amina')
        self.agent = user('agent', role=User.Role.AGENT)
        self.order = Order.reserve(self.x, self.buyer, **ADDRESS)

    def act(self, who, action, reason=''):
        self.login(who)
        self.client.post(reverse('orders:action', args=[self.order.pk]), {'action': action, 'reason': reason})
        self.order.refresh_from_db()
        self.x.refresh_from_db()
        return self.order.status

    def test_happy_path_ends_sold(self):
        self.assertEqual(self.act(self.buyer, 'confirm'), 'pending')     # buyers cannot confirm themselves
        self.assertEqual(self.act(self.s, 'ship'), 'pending')            # not before the phone confirmation
        self.assertEqual(self.act(self.agent, 'confirm'), 'confirmed')
        self.assertEqual(self.act(self.s, 'ship'), 'shipped')
        self.assertEqual(self.act(self.buyer, 'received'), 'delivered')
        self.assertEqual(self.x.status, 'sold')
        self.assertEqual(OrderEvent.objects.filter(order=self.order).count(), 4)

    def test_cancel_puts_listing_back_on_sale(self):
        self.assertEqual(self.act(self.s, 'cancel'), 'pending')          # seller must give a reason
        self.assertEqual(self.act(self.s, 'cancel', 'Article cassé'), 'cancelled')
        self.assertEqual(self.x.status, 'active')
        self.assertEqual(self.order.cancel_reason, 'Article cassé')

    def test_buyer_cancels_only_while_pending(self):
        self.act(self.agent, 'confirm')
        self.assertEqual(self.act(self.buyer, 'cancel'), 'confirmed')

    def test_agent_cannot_confirm_own_purchase(self):
        o = Order.reserve(listing(self.s, 'Autre'), self.agent, **ADDRESS)
        self.assertNotIn('confirm', o.allowed_actions(self.agent))

    def test_address_hidden_from_seller_until_confirmed(self):
        self.login(self.s)
        self.assertNotContains(self.client.get(self.order.get_absolute_url()), ADDRESS['address'])
        self.act(self.agent, 'confirm')
        self.login(self.s)
        self.assertContains(self.client.get(self.order.get_absolute_url()), ADDRESS['address'])

    def test_strangers_cannot_see_order(self):
        self.login(user('stranger'))
        self.assertEqual(self.client.get(self.order.get_absolute_url()).status_code, 404)
        self.login(user('mod', role=User.Role.MODERATOR))
        self.assertEqual(self.client.get(self.order.get_absolute_url()).status_code, 404)
        self.login(self.agent)
        self.assertEqual(self.client.get(self.order.get_absolute_url()).status_code, 200)

    def test_review_once_after_delivery(self):
        url = reverse('orders:review', args=[self.order.pk])
        self.login(self.buyer)
        self.client.post(url, {'rating': 5, 'comment': 'Parfait'})
        self.assertFalse(Review.objects.exists())                       # not delivered yet
        self.act(self.agent, 'confirm')
        self.act(self.agent, 'deliver')
        self.login(user('intrus'))
        self.assertEqual(self.client.post(url, {'rating': 1}).status_code, 404)
        self.login(self.buyer)
        self.client.post(url, {'rating': 9})
        self.assertFalse(Review.objects.exists())
        self.client.post(url, {'rating': 4, 'comment': 'Conforme'})
        self.client.post(url, {'rating': 1, 'comment': 'Changement d’avis'})
        r = Review.objects.get()
        self.assertEqual((r.rating, r.seller), (4, self.s))
        page = self.client.get(reverse('sellers:profile', args=[self.s.username]))
        self.assertContains(page, '4,0 sur 5')
        self.assertContains(page, 'Conforme')

    def test_reserved_listing_cannot_be_reserved_again(self):
        self.login(user('youssef'))
        r = self.client.get(reverse('orders:reserve', args=[self.x.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Listing.objects.get(pk=self.x.pk).status, 'reserved')
