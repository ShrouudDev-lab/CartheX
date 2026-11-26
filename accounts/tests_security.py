"""Attack regression tests: each test replays an attack found during the security review."""
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import override_settings
from django.urls import reverse

from .models import PhoneVerification, User
from .tests import TestCase

PW = 'Str0ng-pass-99'


def reg(client, username, phone, ip='10.0.0.1'):
    return client.post(reverse('accounts:register'),
                       {'username': username, 'phone': phone, 'password1': PW, 'password2': PW},
                       REMOTE_ADDR=ip)


class PhoneSquattingTests(TestCase):
    """Attack: register a victim's number, never verify it -> the victim can never sign up."""

    def test_victim_can_still_register_and_verify(self):
        with mock.patch('accounts.views.send_sms'):
            reg(self.client, 'attacker', '98111222')
            self.client.post(reverse('accounts:logout'))
            r = reg(self.client, 'victim', '98111222', ip='10.0.0.2')
        self.assertRedirects(r, reverse('accounts:verify_phone'))
        victim = User.objects.get(username='victim')
        _, code = PhoneVerification.issue(victim)
        self.client.post(reverse('accounts:verify_phone'), {'code': code})
        victim.refresh_from_db()
        self.assertTrue(victim.phone_verified)

    def test_squatter_cannot_verify_after_owner(self):
        owner = User.objects.create_user('owner', password=PW, phone='98111222', phone_verified=True)
        squatter = User.objects.create_user('sq', password=PW, phone='98111222')
        _, code = PhoneVerification.issue(squatter)
        self.client.force_login(squatter)
        self.client.post(reverse('accounts:verify_phone'), {'code': code})
        squatter.refresh_from_db()
        self.assertFalse(squatter.phone_verified)
        self.assertTrue(User.objects.get(pk=owner.pk).phone_verified)

    def test_number_with_spaces_accepted(self):
        with mock.patch('accounts.views.send_sms'):
            reg(self.client, 'spaced', '22 123 456')
        self.assertEqual(User.objects.get(username='spaced').phone, '+21622123456')


class SmsPumpingTests(TestCase):
    """Attack: script sign-ups to make CartheX pay for thousands of SMS (toll fraud)."""

    def test_signups_from_one_ip_are_capped(self):
        with mock.patch('accounts.views.send_sms') as sms:
            for i in range(30):
                reg(self.client, f'bot{i}', f'9{i:07d}')
                self.client.post(reverse('accounts:logout'))
        self.assertLessEqual(User.objects.count(), settings.REGISTER_LIMIT_PER_IP_HOUR)
        self.assertLessEqual(sms.call_count, settings.REGISTER_LIMIT_PER_IP_HOUR)

    def test_one_number_cannot_be_bombed_from_many_accounts(self):
        with mock.patch('accounts.views.send_sms') as sms:
            for i in range(12):
                u = User.objects.create_user(f'u{i}', password=PW, phone='98111222')
                self.client.force_login(u)
                self.client.post(reverse('accounts:resend_code'), REMOTE_ADDR=f'10.1.0.{i}')
        self.assertEqual(sms.call_count, settings.SMS_LIMITS['per_phone_hour'])

    @override_settings(SMS_LIMITS={'per_phone_hour': 5, 'per_ip_hour': 10, 'global_day': 3})
    def test_global_daily_budget(self):
        with mock.patch('accounts.views.send_sms') as sms:
            for i in range(6):
                u = User.objects.create_user(f'g{i}', password=PW, phone=f'9811{i:04d}')
                self.client.force_login(u)
                self.client.post(reverse('accounts:resend_code'), REMOTE_ADDR=f'10.2.0.{i}')
        self.assertEqual(sms.call_count, 3)


class LoginBruteForceTests(TestCase):
    """Attack: unlimited password guessing on /comptes/connexion/ and on the admin login."""

    def setUp(self):
        self.user = User.objects.create_user('target', password=PW)

    def guess(self, url, n, ip='10.0.0.9', password='wrong-guess'):
        for _ in range(n):
            self.client.post(url, {'username': 'target', 'password': password}, REMOTE_ADDR=ip)

    def test_lockout_after_five_failures_even_with_right_password(self):
        url = reverse('accounts:login')
        self.guess(url, 5)
        r = self.client.post(url, {'username': 'target', 'password': PW}, REMOTE_ADDR='10.0.0.9')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Trop de tentatives')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_admin_login_is_throttled_too(self):
        url = reverse('admin:login')
        User.objects.filter(pk=self.user.pk).update(is_staff=True, is_superuser=True)
        self.guess(url, 5)
        self.client.post(url, {'username': 'target', 'password': PW}, REMOTE_ADDR='10.0.0.9')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_spoofed_forwarded_for_does_not_reset_counter(self):
        url = reverse('accounts:login')
        for i in range(5):
            self.client.post(url, {'username': 'target', 'password': 'x'},
                             REMOTE_ADDR='10.0.0.9', HTTP_X_FORWARDED_FOR=f'1.2.3.{i}')
        self.client.post(url, {'username': 'target', 'password': PW},
                         REMOTE_ADDR='10.0.0.9', HTTP_X_FORWARDED_FOR='9.9.9.9')
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_success_resets_counter(self):
        url = reverse('accounts:login')
        self.guess(url, 4)
        self.client.post(url, {'username': 'target', 'password': PW}, REMOTE_ADDR='10.0.0.9')
        self.assertIn('_auth_user_id', self.client.session)

    def test_password_reset_is_throttled(self):
        url = reverse('accounts:password_reset')
        for _ in range(8):
            self.client.post(url, {'email': 'x@example.com'}, REMOTE_ADDR='10.0.0.5')
        r = self.client.post(url, {'email': 'x@example.com'}, REMOTE_ADDR='10.0.0.5')
        self.assertContains(r, 'Trop de demandes')


class CodeRaceTests(TestCase):
    """Attack: fire parallel guesses so each request sees a stale attempt counter."""

    @override_settings(PHONE_CODE_MAX_ATTEMPTS=3)
    def test_stale_copies_share_one_counter(self):
        u = User.objects.create_user('r', password=PW, phone='98000001')
        rec, code = PhoneVerification.issue(u)
        a = PhoneVerification.objects.get(pk=rec.pk)
        b = PhoneVerification.objects.get(pk=rec.pk)
        wrong = '000000' if code != '000000' else '111111'
        a.verify(wrong); a.verify(wrong)
        b.verify(wrong)                   # b was loaded with attempts=0
        self.assertFalse(b.verify(code))  # limit reached across both copies
        self.assertEqual(PhoneVerification.objects.get(pk=rec.pk).attempts, 3)


class IdentitySpoofingTests(TestCase):
    def test_case_variant_username_refused(self):
        User.objects.create_user('Amen', password=PW)
        with mock.patch('accounts.views.send_sms'):
            reg(self.client, 'amen', '98111333')
        self.assertFalse(User.objects.filter(username='amen').exists())

    def test_reserved_username_refused(self):
        with mock.patch('accounts.views.send_sms'):
            reg(self.client, 'CartheX_Support', '98111444')
        self.assertFalse(User.objects.filter(username='CartheX_Support').exists())


class HeaderTests(TestCase):
    def test_strict_headers_on_pages(self):
        r = self.client.get('/')
        csp = r['Content-Security-Policy']
        for part in ("default-src 'self'", "script-src 'self'", "object-src 'none'",
                     "frame-ancestors 'none'", "base-uri 'none'", "form-action 'self'"):
            self.assertIn(part, csp)
        self.assertNotIn('unsafe-inline', csp)
        self.assertIn('camera=()', r['Permissions-Policy'])
        self.assertEqual(r['X-Frame-Options'], 'DENY')
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')

    def test_signed_in_pages_not_cached(self):
        u = User.objects.create_user('c', password=PW, phone='98000002', phone_verified=True)
        self.client.force_login(u)
        self.assertIn('no-store', self.client.get('/')['Cache-Control'])

    def test_no_inline_script_or_style_in_pages(self):
        for name in ('home', 'accounts:login', 'accounts:register', 'accounts:password_reset'):
            html = self.client.get(reverse(name)).content.decode()
            self.assertNotRegex(html, r'<script(?![^>]*\bsrc=)[^>]*>', name)
            self.assertNotIn(' style="', html, name)
            self.assertNotRegex(html, r'\son[a-z]+="', name)  # no onclick= etc.

    def test_huge_body_refused_before_parsing(self):
        r = self.client.generic('POST', reverse('accounts:login'), b'x',
                                CONTENT_LENGTH=str(settings.MAX_REQUEST_BYTES + 1))
        self.assertEqual(r.status_code, 413)

    def test_security_txt(self):
        r = self.client.get('/.well-known/security.txt')
        self.assertContains(r, 'Contact:')


class StaffSessionTests(TestCase):
    def test_reviewer_session_is_short(self):
        mod = User.objects.create_user('mod', password=PW, role=User.Role.MODERATOR)
        self.client.post(reverse('accounts:login'), {'username': 'mod', 'password': PW})
        self.assertEqual(self.client.session.get_expiry_age(), settings.STAFF_SESSION_SECONDS)
        self.assertLess(settings.STAFF_SESSION_SECONDS, settings.SESSION_COOKIE_AGE)


class ProductionSettingsTests(TestCase):
    def _boot(self, **env):
        base = {k: v for k, v in os.environ.items() if not k.startswith('DJANGO_')}
        base.update(env, DJANGO_SETTINGS_MODULE='config.settings')
        return subprocess.run([sys.executable, '-c', 'import django; django.setup()'],
                              cwd=Path(settings.BASE_DIR), env=base, capture_output=True, text=True)

    def test_refuses_to_start_without_secret_key(self):
        r = self._boot(DJANGO_DEBUG='0')
        self.assertNotEqual(r.returncode, 0)
        self.assertIn('DJANGO_SECRET_KEY', r.stderr)

    def test_refuses_wildcard_hosts(self):
        r = self._boot(DJANGO_DEBUG='0', DJANGO_SECRET_KEY='k' * 64, DJANGO_ALLOWED_HOSTS='*')
        self.assertNotEqual(r.returncode, 0)

    def test_starts_when_configured(self):
        r = self._boot(DJANGO_DEBUG='0', DJANGO_SECRET_KEY='k' * 64, DJANGO_ALLOWED_HOSTS='carthex.tn')
        self.assertEqual(r.returncode, 0, r.stderr)
