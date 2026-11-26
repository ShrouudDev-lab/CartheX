from django.core.management import CommandError, call_command
from django.urls import reverse

from accounts.models import User
from listings.models import Comment, Listing
from listings.testing import Base, listing, seller, user
from orders.models import Order
from orders.tests import ADDRESS

from .models import ModerationAction


class AccessTests(Base):
    PAGES = {
        'overview': 'dashboard:overview', 'sellers': 'dashboard:sellers', 'users': 'dashboard:users',
        'listings': 'dashboard:listings', 'comments': 'dashboard:comments', 'orders': 'dashboard:orders',
        'journal': 'dashboard:journal',
    }
    EXPECT = {
        'member': set(),
        'agent': {'overview', 'orders'},
        'moderator': {'overview', 'sellers', 'listings', 'comments'},
        'admin': set(PAGES),
    }

    def test_role_matrix(self):
        for role, allowed in self.EXPECT.items():
            self.login(user(f'u-{role}', role=role))
            for page, name in self.PAGES.items():
                code = self.client.get(reverse(name)).status_code
                self.assertEqual(code, 200 if page in allowed else 403, f'{role} → {page}')

    def test_anonymous_redirected_to_login(self):
        r = self.client.get(reverse('dashboard:overview'))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse('accounts:login'), r['Location'])

    def test_superuser_without_phone_sees_everything(self):
        self.login(User.objects.create_superuser('root', 'r@x.tn', 'pw-Test-12345'))
        self.assertContains(self.client.get('/'), 'Ouvrir le tableau de bord')
        self.assertEqual(self.client.get(reverse('dashboard:journal')).status_code, 200)


class UserManagementTests(Base):
    def setUp(self):
        self.admin = self.login(user('chef', role=User.Role.ADMIN))
        self.member = user('amina')

    def test_change_role_is_logged(self):
        self.client.post(reverse('dashboard:user_role', args=[self.member.pk]), {'role': 'moderator'})
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, 'moderator')
        self.assertTrue(ModerationAction.objects.filter(kind='role', target_user=self.member, actor=self.admin).exists())

    def test_admin_cannot_create_admins_or_touch_self_or_superusers(self):
        self.client.post(reverse('dashboard:user_role', args=[self.member.pk]), {'role': 'admin'})
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, 'member')
        self.client.post(reverse('dashboard:user_role', args=[self.admin.pk]), {'role': 'member'})
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, 'admin')
        root = User.objects.create_superuser('root', 'r@x.tn', 'pw-Test-12345')
        self.client.post(reverse('dashboard:user_active', args=[root.pk]), {'reason': 'test'})
        root.refresh_from_db()
        self.assertTrue(root.is_active)
        other_admin = user('admin2', role=User.Role.ADMIN)
        self.client.post(reverse('dashboard:user_active', args=[other_admin.pk]), {'reason': 'coup d’État'})
        other_admin.refresh_from_db()
        self.assertTrue(other_admin.is_active)

    def test_superuser_can_create_admin(self):
        self.login(User.objects.create_superuser('root', 'r@x.tn', 'pw-Test-12345'))
        self.client.post(reverse('dashboard:user_role', args=[self.member.pk]), {'role': 'admin'})
        self.member.refresh_from_db()
        self.assertEqual(self.member.role, 'admin')

    def test_suspend_needs_reason_and_hides_listings(self):
        s = seller('vendeur')
        x = listing(s)
        url = reverse('dashboard:user_active', args=[s.pk])
        self.client.post(url, {'reason': ''})
        s.refresh_from_db()
        self.assertTrue(s.is_active)
        self.client.post(url, {'reason': 'Arnaque signalée'})
        s.refresh_from_db()
        self.assertFalse(s.is_active)
        self.assertNotContains(self.client.get(reverse('listings:catalogue')), x.title)
        self.assertTrue(ModerationAction.objects.filter(kind='deactivate', reason='Arnaque signalée').exists())
        self.client.post(url)
        s.refresh_from_db()
        self.assertTrue(s.is_active)

    def test_journal_is_append_only(self):
        a = ModerationAction.log(self.admin, 'role', 'x')
        a.reason = 'edited'
        with self.assertRaises(PermissionError):
            a.save()


class ModerationTests(Base):
    def setUp(self):
        self.mod = self.login(user('mod', role=User.Role.MODERATOR))
        self.s = seller()
        self.x = listing(self.s)

    def test_hide_listing_releases_buyer_and_restore(self):
        o = Order.reserve(self.x, user('amina'), **ADDRESS)
        url = reverse('dashboard:listing_moderate', args=[self.x.pk])
        self.client.post(url, {'reason': ''})
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 'reserved')
        self.client.post(url, {'reason': 'Contrefaçon'})
        self.x.refresh_from_db()
        o.refresh_from_db()
        self.assertEqual((self.x.status, self.x.moderation_reason, o.status), ('hidden', 'Contrefaçon', 'cancelled'))
        self.client.post(url)
        self.x.refresh_from_db()
        self.assertEqual(self.x.status, 'active')
        self.assertEqual(ModerationAction.objects.count(), 2)

    def test_hide_comment(self):
        c = Comment.objects.create(listing=self.x, author=user('troll'), body='Insulte')
        self.client.post(reverse('dashboard:comment_moderate', args=[c.pk]), {'reason': 'Insulte'})
        c.refresh_from_db()
        self.assertTrue(c.hidden)
        self.assertEqual(c.hidden_by, self.mod)
        self.client.logout()
        self.assertNotContains(self.client.get(self.x.get_absolute_url()), 'Insulte')

    def test_moderator_cannot_touch_orders_or_users(self):
        u = user('amina')
        self.assertEqual(self.client.post(reverse('dashboard:user_role', args=[u.pk]), {'role': 'moderator'}).status_code, 403)
        o = Order.reserve(self.x, u, **ADDRESS)
        self.client.post(reverse('orders:action', args=[o.pk]), {'action': 'confirm'})
        o.refresh_from_db()
        self.assertEqual(o.status, 'pending')


class SeedTests(Base):
    def test_seed_refuses_without_debug(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo')

    def test_seed_creates_admin_and_demo(self):
        with self.settings(DEBUG=True):
            call_command('seed_demo', password='pw-Demo-12345', stdout=open('/dev/null', 'w'))
        admin = User.objects.get(username='admin')
        self.assertTrue(admin.is_admin and admin.has_dashboard)
        self.assertGreater(Listing.objects.public().count(), 5)
        self.assertTrue(Order.objects.filter(status='pending').exists())
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse('dashboard:overview')).status_code, 200)
