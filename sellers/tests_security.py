"""Attack regression tests for seller verification and ID documents."""
import io
from datetime import timedelta

from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from .models import DocumentAccessLog, SellerDocument, SellerProfile, VerificationEvent
from .tests import JPG, PDF, PNG, Base, member, moderator, submit, upload


def jpeg_with_gps():
    img = Image.new('RGB', (80, 50), (10, 80, 50))
    exif = Image.Exif()
    exif[0x010F] = 'PhoneMaker'                  # camera make
    gps = {1: 'N', 2: (34.0, 25.0, 0.0), 3: 'E', 4: (8.0, 47.0, 0.0)}  # Gafsa
    exif[0x8825] = gps
    buf = io.BytesIO()
    img.save(buf, format='JPEG', exif=exif.tobytes())
    return buf.getvalue()


class UploadAttackTests(Base):
    def setUp(self):
        self.user = member()
        self.client.force_login(self.user)

    def post(self, front, back=None):
        return self.client.post(reverse('sellers:apply'), {
            'display_name': 'Sami Phones', 'bio': '', 'id_front': front, 'id_back': back or upload('b.png', PNG)})

    def stored(self, kind='id_front'):
        doc = SellerDocument.objects.get(kind=kind)
        with doc.file.open('rb') as fh:
            return fh.read()

    def test_gps_and_camera_metadata_removed(self):
        raw = jpeg_with_gps()
        self.assertIn(b'PhoneMaker', raw)
        self.post(upload('id.jpg', raw))
        data = self.stored()
        self.assertNotIn(b'PhoneMaker', data)
        self.assertFalse(Image.open(io.BytesIO(data)).getexif())

    def test_polyglot_payload_destroyed(self):
        evil = PNG + b'<html><script>alert(document.cookie)</script></html>'
        self.post(upload('id.png', evil))
        self.assertNotIn(b'<script>', self.stored())

    @override_settings(ID_DOC_MAX_PIXELS=1000)
    def test_decompression_bomb_refused(self):
        self.post(upload('id.png', PNG))  # 64x40 = 2560 px > 1000
        self.assertFalse(SellerProfile.objects.exists())

    def test_truncated_image_refused(self):
        self.post(upload('id.jpg', JPG[:40]))
        self.assertFalse(SellerProfile.objects.exists())

    def test_pdf_with_javascript_refused(self):
        evil = b'%PDF-1.4\n1 0 obj << /Type /Catalog /OpenAction << /S /JavaScript /JS (app.alert(1)) >> >> endobj\n%%EOF\n'
        self.post(upload('id.pdf', evil))
        self.assertFalse(SellerProfile.objects.exists())

    def test_clean_pdf_accepted(self):
        self.post(upload('id.pdf', PDF))
        self.assertTrue(SellerProfile.objects.exists())

    def test_official_looking_name_refused(self):
        self.client.post(reverse('sellers:apply'), {
            'display_name': 'CartheX Officiel', 'bio': '', 'id_front': upload('a.png'), 'id_back': upload('b.png')})
        self.assertFalse(SellerProfile.objects.exists())

    def test_bidi_override_stripped_from_name(self):
        self.client.post(reverse('sellers:apply'), {
            'display_name': 'Sami‮ Phones​', 'bio': '', 'id_front': upload('a.png'), 'id_back': upload('b.png')})
        self.assertEqual(SellerProfile.objects.get().display_name, 'Sami Phones')

    def test_stored_files_are_owner_only(self):
        self.post(upload('id.png', PNG))
        import os
        mode = os.stat(SellerDocument.objects.first().file.path).st_mode & 0o777
        self.assertEqual(mode, 0o600)


class AuditTrailTests(Base):
    def setUp(self):
        self.owner, self.mod = member(), moderator()
        self.profile = submit(self.owner)

    def open_doc(self):
        self.client.force_login(self.mod)
        doc = self.profile.documents.first()
        r = self.client.get(reverse('sellers:document', args=[doc.pk]), REMOTE_ADDR='10.9.9.9')
        b''.join(r.streaming_content)
        return r

    def test_access_log_survives_purge(self):
        self.open_doc()
        self.profile.decide(self.mod, 'approved')
        SellerProfile.objects.filter(pk=self.profile.pk).update(docs_expire_at=timezone.now() - timedelta(seconds=1))
        with self.captureOnCommitCallbacks(execute=True):
            call_command('purge_id_documents', stdout=io.StringIO())
        log = DocumentAccessLog.objects.get()
        self.assertIsNone(log.document)
        self.assertEqual(log.owner_username, self.owner.username)
        self.assertEqual(log.user, self.mod)
        self.assertEqual(log.ip, '10.9.9.9')

    def test_access_log_survives_resubmission(self):
        self.open_doc()
        self.profile.decide(self.mod, 'correction', 'Flou')
        with self.captureOnCommitCallbacks(execute=True):
            SellerProfile.submit(self.owner, 'Sami Phones', '', upload('n.png'), upload('m.png'))
        self.assertEqual(DocumentAccessLog.objects.count(), 1)

    def test_history_cannot_be_edited(self):
        ev = VerificationEvent.objects.first()
        ev.reason = 'rewritten'
        with self.assertRaises(PermissionError):
            ev.save()

    def test_image_served_sandboxed(self):
        r = self.open_doc()
        self.assertIn('sandbox', r['Content-Security-Policy'])
        self.assertEqual(r['Referrer-Policy'], 'no-referrer')


class RetentionGapTests(Base):
    def test_abandoned_correction_is_purged(self):
        owner, mod = member(), moderator()
        p = submit(owner)
        p.decide(mod, 'correction', 'Verso flou')
        p.refresh_from_db()
        self.assertIsNotNone(p.docs_expire_at)
        SellerProfile.objects.filter(pk=p.pk).update(docs_expire_at=timezone.now() - timedelta(seconds=1))
        with self.captureOnCommitCallbacks(execute=True):
            call_command('purge_id_documents', stdout=io.StringIO())
        self.assertEqual(p.documents.count(), 0)


class ReviewRaceTests(Base):
    def test_second_moderator_with_stale_page_cannot_overwrite(self):
        owner, mod1, mod2 = member(), moderator(), moderator('mod2', '+21622000005')
        p = submit(owner)
        stale = SellerProfile.objects.get(pk=p.pk)  # mod2 opened the page earlier
        p.decide(mod1, 'rejected', 'Faux document')
        with self.assertRaises(ValueError):
            stale.decide(mod2, 'approved')
        self.assertEqual(SellerProfile.objects.get(pk=p.pk).status, 'rejected')

    def test_failed_resubmission_keeps_old_files(self):
        owner, mod = member(), moderator()
        p = submit(owner)
        p.decide(mod, 'correction', 'x')
        paths = [d.file.path for d in p.documents.all()]
        import os
        try:
            with self.captureOnCommitCallbacks(execute=True):
                from django.db import transaction
                with transaction.atomic():
                    p.delete_documents()
                    raise RuntimeError('crash mid-resubmission')
        except RuntimeError:
            pass
        self.assertTrue(all(os.path.exists(x) for x in paths))
