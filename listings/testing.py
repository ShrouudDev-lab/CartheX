"""Shared helpers for the listings, orders and dashboard tests."""
import io
import shutil
import tempfile
from decimal import Decimal

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from PIL import Image

from accounts.models import User
from sellers.models import SellerProfile

from .images import process_photo, save_photos
from .models import Category, Listing

MEDIA = tempfile.mkdtemp()
PW = 'pw-Test-12345'


def jpeg(size=(400, 300), exif_gps=False):
    buf = io.BytesIO()
    img = Image.new('RGB', size, (31, 107, 79))
    kwargs = {}
    if exif_gps:
        exif = Image.Exif()
        exif[0x010F] = 'PhoneMaker'          # Make
        exif[0x8825] = {1: 'N', 2: (34.0, 25.0, 0.0)}  # GPS IFD
        kwargs['exif'] = exif
    img.save(buf, format='JPEG', **kwargs)
    return buf.getvalue()


def photo(name='p.jpg', data=None):
    return SimpleUploadedFile(name, data or jpeg(), content_type='image/jpeg')


_n = [0]


def user(name, *, verified=True, role=User.Role.MEMBER, city='Gafsa', **extra):
    _n[0] += 1
    return User.objects.create_user(name, password=PW, phone=f'+2162{_n[0]:07d}', phone_verified=verified,
                                    role=role, city=city, **extra)


def seller(name='sami', status=SellerProfile.Status.APPROVED, **kw):
    u = user(name, **kw)
    SellerProfile.objects.create(user=u, display_name=name.title() + ' Shop', status=status)
    return u


def listing(owner, title='iPhone 12 bleu', price='1000', city='Gafsa', cat='telephones', **kw):
    x = Listing.objects.create(seller=owner, title=title, description='Très bon état, vendu avec chargeur.',
                               category=Category.objects.get(slug=cat), condition='good',
                               price=Decimal(price), city=city, **kw)
    save_photos(x, [process_photo(photo())])
    return x


@override_settings(MEDIA_ROOT=MEDIA)
class Base(TestCase):
    @classmethod
    def _pre_setup(cls):
        super()._pre_setup()
        cache.clear()

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def login(self, u):
        self.client.force_login(u)
        return u
