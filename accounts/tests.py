from datetime import timedelta
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import PhoneVerification, User, normalize_phone


def make_user(phone='+21622123456', verified=False, name='sami'):
    return User.objects.create_user(name, password='pw-Test-12345', phone=phone, phone_verified=verified)


class PhoneNormalizationTests(TestCase):
    def test_variants_give_same_number(self):
        for raw in ('22123456', '+21622123456', '0021622123456', '22 123 456'):
            self.assertEqual(normalize_phone(raw), '+21622123456')


class RegistrationTests(TestCase):
    data = {'username': 'amen', 'phone': '22123456', 'email': '',
            'password1': 'Str0ng-pass-99', 'password2': 'Str0ng-pass-99'}

    def test_register_logs_in_and_sends_code(self):
        with mock.patch('accounts.views.send_sms') as sms:
            r = self.client.post(reverse('accounts:register'), self.data)
        self.assertRedirects(r, reverse('accounts:verify_phone'))
        u = User.objects.get(username='amen')
        self.assertEqual(u.phone, '+21622123456')
        self.assertFalse(u.phone_verified)
        self.assertFalse(u.can_order)  # RM01
        sms.assert_called_once()

    def test_duplicate_phone_refused(self):
        make_user()
        r = self.client.post(reverse('accounts:register'), self.data)
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username='amen').exists())

    def test_bad_phone_refused(self):
        r = self.client.post(reverse('accounts:register'), {**self.data, 'phone': '123'})
        self.assertFalse(User.objects.filter(username='amen').exists())


class VerificationTests(TestCase):
    def setUp(self):
        self.user = make_user()
        self.client.force_login(self.user)

    def issue(self):
        return PhoneVerification.issue(self.user)

    def test_code_is_hashed(self):
        rec, code = self.issue()
        self.assertNotIn(code, rec.code_hash)

    def test_right_code_verifies_user(self):
        _, code = self.issue()
        self.client.post(reverse('accounts:verify_phone'), {'code': code})
        self.user.refresh_from_db()
        self.assertTrue(self.user.phone_verified)
        self.assertTrue(self.user.can_order)

    def test_wrong_code_does_not_verify(self):
        self.issue()
        self.client.post(reverse('accounts:verify_phone'), {'code': '000000'})
        self.user.refresh_from_db()
        self.assertFalse(self.user.phone_verified)

    def test_code_cannot_be_reused(self):
        rec, code = self.issue()
        self.assertTrue(rec.verify(code))
        self.assertFalse(rec.verify(code))

    def test_expired_code_refused(self):
        rec, code = self.issue()
        rec.expires_at = timezone.now() - timedelta(seconds=1)
        rec.save()
        self.assertFalse(rec.verify(code))

    @override_settings(PHONE_CODE_MAX_ATTEMPTS=3)
    def test_too_many_attempts_locks_code(self):
        rec, code = self.issue()
        for _ in range(3):
            rec.verify('999999' if code != '999999' else '111111')
        self.assertFalse(rec.verify(code))

    @override_settings(PHONE_CODE_MAX_SENDS_PER_HOUR=2)
    def test_resend_is_rate_limited(self):
        with mock.patch('accounts.views.send_sms'):
            for _ in range(5):
                self.client.post(reverse('accounts:resend_code'))
        self.assertEqual(PhoneVerification.objects.filter(user=self.user).count(), 2)


class AccessTests(TestCase):
    def test_verify_page_needs_login(self):
        r = self.client.get(reverse('accounts:verify_phone'))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse('accounts:login'), r.url)

    def test_home_loads(self):
        self.assertEqual(self.client.get('/').status_code, 200)

    def test_staff_roles(self):
        u = make_user(name='mod')
        u.role = User.Role.MODERATOR
        self.assertTrue(u.is_staff_member)
        self.assertFalse(make_user('+21622000001', name='x').is_staff_member)


class NoPhoneAccountTests(TestCase):
    """Staff/superuser accounts may have no phone: they must not be asked to verify one."""

    def setUp(self):
        self.admin = User.objects.create_superuser('boss', password='pw-Test-12345')
        self.client.force_login(self.admin)

    def test_verify_page_redirects_home(self):
        r = self.client.get(reverse('accounts:verify_phone'))
        self.assertRedirects(r, reverse('home'))

    def test_no_sms_sent_and_no_prompt(self):
        with mock.patch('accounts.views.send_sms') as sms:
            self.client.post(reverse('accounts:resend_code'))
        sms.assert_not_called()
        r = self.client.get('/')
        self.assertNotContains(r, 'vérifier mon téléphone')


from django.core.cache import cache  # noqa: E402
from django.test import override_settings  # noqa: E402


class PhoneWithSpacesTests(TestCase):
    data = {'username': 'spacey', 'email': '', 'password1': 'pw-Test-12345', 'password2': 'pw-Test-12345'}

    def test_spaces_accepted(self):
        for i, raw in enumerate(['22 123 456', '+216 22 123 457', '22.123.458', '0021622 123459']):
            self.client.logout()
            r = self.client.post(reverse('accounts:register'), {**self.data, 'username': f'u{i}', 'phone': raw})
            self.assertEqual(r.status_code, 302, raw)
        self.assertEqual(User.objects.get(username='u0').phone, '+21622123456')

    def test_still_rejects_short_and_letters(self):
        for raw in ['123 45', 'abcdefgh', '221234567']:
            r = self.client.post(reverse('accounts:register'), {**self.data, 'phone': raw})
            self.assertEqual(r.status_code, 200, raw)


@override_settings(LOGIN_MAX_FAILURES=3, RESET_MAX_REQUESTS=2)
class ThrottleTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user(verified=True)

    def test_login_blocked_after_failures(self):
        url = reverse('accounts:login')
        for _ in range(3):
            self.assertEqual(self.client.post(url, {'username': 'sami', 'password': 'bad'}).status_code, 200)
        # even the right password is refused while blocked
        self.assertEqual(self.client.post(url, {'username': 'sami', 'password': 'pw-Test-12345'}).status_code, 429)

    def test_other_username_not_blocked(self):
        url = reverse('accounts:login')
        for _ in range(3):
            self.client.post(url, {'username': 'sami', 'password': 'bad'})
        make_user(phone='+21622123999', name='leila')
        r = self.client.post(url, {'username': 'leila', 'password': 'pw-Test-12345'})
        self.assertEqual(r.status_code, 302)

    def test_successful_login_resets_counter(self):
        url = reverse('accounts:login')
        for _ in range(2):
            self.client.post(url, {'username': 'sami', 'password': 'bad'})
        self.assertEqual(self.client.post(url, {'username': 'sami', 'password': 'pw-Test-12345'}).status_code, 302)
        self.client.logout()
        for _ in range(2):
            self.assertEqual(self.client.post(url, {'username': 'sami', 'password': 'bad'}).status_code, 200)

    def test_password_reset_throttled(self):
        url = reverse('accounts:password_reset')
        self.assertEqual(self.client.post(url, {'email': 'a@b.tn'}).status_code, 302)
        self.assertEqual(self.client.post(url, {'email': 'a@b.tn'}).status_code, 302)
        self.assertEqual(self.client.post(url, {'email': 'a@b.tn'}).status_code, 429)
