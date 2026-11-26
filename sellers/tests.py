import io
import shutil
import tempfile
from datetime import timedelta

from django.core.cache import cache
from PIL import Image

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .models import DocumentAccessLog, SellerDocument, SellerProfile, VerificationEvent

def _image(fmt, size=(64, 40)):
    buf = io.BytesIO()
    Image.new('RGB', size, (20, 90, 60)).save(buf, format=fmt)
    return buf.getvalue()


PNG = _image('PNG')
JPG = _image('JPEG')
PDF = b'%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n'
TMP = tempfile.mkdtemp()


def upload(name='id.png', data=PNG):
    return SimpleUploadedFile(name, data)


def member(name='sami', phone='+21622000001', verified=True):
    return User.objects.create_user(name, password='pw-Test-12345', phone=phone, phone_verified=verified)


def moderator(name='mod', phone='+21622000002'):
    return User.objects.create_user(name, password='pw-Test-12345', phone=phone,
                                    phone_verified=True, role=User.Role.MODERATOR)


def submit(user, **kw):
    return SellerProfile.submit(user, kw.get('display_name', 'Sami Phones'), '', upload('a.png'), upload('b.jpg', JPG))


@override_settings(PRIVATE_MEDIA_ROOT=TMP)
class Base(TestCase):
    @classmethod
    def _pre_setup(cls):
        super()._pre_setup()
        cache.clear()  # rate-limit counters must not leak between tests

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TMP, ignore_errors=True)


class ApplyTests(Base):
    def setUp(self):
        self.user = member()
        self.client.force_login(self.user)

    def post(self, **over):
        data = {'display_name': 'Sami Phones', 'bio': '', 'id_front': upload('f.png'),
                'id_back': upload('b.pdf', PDF)}
        data.update(over)
        return self.client.post(reverse('sellers:apply'), data)

    def test_needs_verified_phone(self):
        u = member('nophone', '+21622000009', verified=False)
        self.client.force_login(u)
        r = self.client.get(reverse('sellers:apply'))
        self.assertRedirects(r, reverse('accounts:verify_phone'))

    def test_anonymous_redirected_to_login(self):
        self.client.logout()
        r = self.client.get(reverse('sellers:apply'))
        self.assertIn(reverse('accounts:login'), r.url)

    def test_valid_application_creates_pending_profile(self):
        r = self.post()
        self.assertRedirects(r, reverse('sellers:status'))
        p = SellerProfile.objects.get(user=self.user)
        self.assertEqual(p.status, 'pending')
        self.assertEqual(p.documents.count(), 2)
        self.assertEqual(p.events.first().kind, 'submitted')

    def test_stored_name_is_random_not_original(self):
        self.post()
        for d in SellerDocument.objects.all():
            self.assertRegex(d.file.name, r'^ids/[0-9a-f]{32}\.(png|pdf|jpg)$')

    def test_rejects_wrong_extension(self):
        self.post(id_front=upload('virus.exe', PNG))
        self.assertFalse(SellerProfile.objects.exists())

    def test_rejects_fake_content(self):
        self.post(id_front=upload('fake.png', b'not an image at all'))
        self.assertFalse(SellerProfile.objects.exists())

    @override_settings(ID_DOC_MAX_BYTES=100)
    def test_rejects_big_file(self):
        self.post()
        self.assertFalse(SellerProfile.objects.exists())

    def test_cannot_apply_twice_while_pending(self):
        self.post()
        r = self.client.get(reverse('sellers:apply'))
        self.assertRedirects(r, reverse('sellers:status'))


class DownloadTests(Base):
    def setUp(self):
        self.owner = member()
        self.other = member('other', '+21622000003')
        self.mod = moderator()
        self.profile = submit(self.owner)
        self.doc = self.profile.documents.first()
        self.url = reverse('sellers:document', args=[self.doc.pk])

    def test_anonymous_cannot_download(self):
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 302)

    def test_other_member_gets_404(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_owner_can_download_and_is_logged(self):
        self.client.force_login(self.owner)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Cache-Control'], 'private, no-store, max-age=0')
        self.assertEqual(r['X-Content-Type-Options'], 'nosniff')
        b''.join(r.streaming_content)
        self.assertEqual(DocumentAccessLog.objects.filter(user=self.owner).count(), 1)

    def test_moderator_can_download(self):
        self.client.force_login(self.mod)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
        b''.join(r.streaming_content)

    def test_file_has_no_public_url(self):
        with self.assertRaises(ValueError):
            self.doc.file.url


class ReviewTests(Base):
    def setUp(self):
        self.owner = member()
        self.mod = moderator()
        self.profile = submit(self.owner)

    def test_member_cannot_open_review_pages(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse('sellers:review_list')).status_code, 403)
        self.assertEqual(self.client.get(reverse('sellers:review_detail', args=[self.profile.pk])).status_code, 403)

    def test_moderator_sees_queue(self):
        self.client.force_login(self.mod)
        r = self.client.get(reverse('sellers:review_list'))
        self.assertContains(r, 'Sami Phones')

    def decide(self, decision, reason=''):
        return self.client.post(reverse('sellers:review_detail', args=[self.profile.pk]),
                                {'decision': decision, 'reason': reason})

    def test_approve_sets_status_history_and_expiry(self):
        self.client.force_login(self.mod)
        self.decide('approved')
        self.profile.refresh_from_db()
        self.assertTrue(self.profile.is_verified)
        self.assertEqual(self.profile.events.first().kind, 'approved')
        self.assertEqual(self.profile.events.first().actor, self.mod)
        self.assertIsNotNone(self.profile.docs_expire_at)

    def test_reject_requires_reason(self):
        self.client.force_login(self.mod)
        self.decide('rejected', '')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, 'pending')

    def test_reject_with_reason(self):
        self.client.force_login(self.mod)
        self.decide('rejected', 'Photo illisible')
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, 'rejected')
        self.assertEqual(self.profile.events.first().reason, 'Photo illisible')

    def test_cannot_review_own_application(self):
        self.profile.user = self.mod
        self.profile.save()
        self.client.force_login(self.mod)
        self.assertEqual(self.decide('approved').status_code, 403)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, 'pending')

    def test_cannot_decide_twice(self):
        self.profile.decide(self.mod, 'approved')
        with self.assertRaises(ValueError):
            self.profile.decide(self.mod, 'rejected', 'x')

    def test_resubmit_after_correction_replaces_documents(self):
        self.profile.decide(self.mod, 'correction', 'Verso manquant')
        old = list(self.profile.documents.values_list('file', flat=True))
        self.client.force_login(self.owner)
        r = self.client.post(reverse('sellers:apply'), {
            'display_name': 'Sami Phones', 'bio': '', 'id_front': upload('n1.png'), 'id_back': upload('n2.png')})
        self.assertRedirects(r, reverse('sellers:status'))
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.status, 'pending')
        self.assertEqual(self.profile.documents.count(), 2)
        self.assertFalse(set(old) & set(self.profile.documents.values_list('file', flat=True)))
        kinds = list(self.profile.events.values_list('kind', flat=True))
        self.assertEqual(kinds.count('submitted'), 2)


class PublicProfileTests(Base):
    def test_badge_only_when_approved(self):
        u, m = member(), moderator()
        p = submit(u)
        url = reverse('sellers:profile', args=[u.username])
        self.assertEqual(self.client.get(url).status_code, 404)  # RM02: not public before verification
        p.decide(m, 'approved')
        r = self.client.get(url)
        self.assertContains(r, 'Vendeur vérifié')
        self.assertNotContains(r, u.phone)


class RetentionTests(Base):
    def test_purge_deletes_files_after_expiry_keeps_history(self):
        u, m = member(), moderator()
        p = submit(u)
        p.decide(m, 'approved')
        paths = [d.file.path for d in p.documents.all()]
        call_command('purge_id_documents', stdout=open('/dev/null', 'w'))
        self.assertEqual(p.documents.count(), 2)  # not expired yet
        SellerProfile.objects.filter(pk=p.pk).update(docs_expire_at=timezone.now() - timedelta(seconds=1))
        with self.captureOnCommitCallbacks(execute=True):
            call_command('purge_id_documents', stdout=open('/dev/null', 'w'))
        self.assertEqual(p.documents.count(), 0)
        import os
        self.assertFalse(any(os.path.exists(x) for x in paths))
        self.assertTrue(p.events.filter(kind='approved').exists())
