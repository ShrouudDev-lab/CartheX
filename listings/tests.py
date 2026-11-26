import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from accounts.models import User
from sellers.models import SellerProfile

from .models import Category, Comment, Like, Listing, ListingPhoto
from .testing import Base, jpeg, listing, photo, seller, user


def form_data(**kw):
    data = {'title': 'Vélo VTT 27,5 pouces', 'category': Category.objects.get(slug='sport').pk, 'condition': 'good',
            'price': '520', 'city': 'Gafsa', 'description': 'Révisé en mars, freins et chaîne neufs.'}
    data.update(kw)
    return data


class PublishTests(Base):
    def test_only_verified_sellers_can_publish(self):
        for status in ('pending', 'rejected', 'correction'):
            u = self.login(seller(f's{status}', status=status))
            r = self.client.get(reverse('listings:create'))
            self.assertRedirects(r, reverse('sellers:status'))
        self.login(user('buyer'))
        self.assertRedirects(self.client.get(reverse('listings:create')), reverse('sellers:apply'))

    def test_verified_seller_publishes_with_photos(self):
        s = self.login(seller())
        r = self.client.post(reverse('listings:create'), {**form_data(), 'photos': [photo('a.jpg'), photo('b.png', self._png())]})
        x = Listing.objects.get()
        self.assertRedirects(r, x.get_absolute_url())
        self.assertEqual((x.seller, x.status, x.photos.count()), (s, 'active', 2))
        for p in x.photos.all():  # random names, always re-encoded to JPEG
            self.assertRegex(p.image.name, r'^listings/[0-9a-f]{32}\.jpg$')

    def _png(self):
        buf = io.BytesIO()
        Image.new('RGBA', (300, 300), (0, 0, 0, 0)).save(buf, format='PNG')
        return buf.getvalue()

    def test_photo_metadata_is_stripped(self):
        self.login(seller())
        self.client.post(reverse('listings:create'), {**form_data(), 'photos': [photo('gps.jpg', jpeg(exif_gps=True))]})
        p = ListingPhoto.objects.get()
        with Image.open(p.image.path) as im:
            self.assertEqual(dict(im.getexif()), {})

    def test_photo_required_and_checked(self):
        self.login(seller())
        r = self.client.post(reverse('listings:create'), form_data())
        self.assertContains(r, 'Ajoutez au moins une photo')
        fake = SimpleUploadedFile('x.jpg', b'<script>alert(1)</script>' * 20)
        r = self.client.post(reverse('listings:create'), {**form_data(), 'photos': [fake]})
        self.assertContains(r, 'ne correspond pas')
        with self.settings(LISTING_MAX_PHOTOS=2):
            r = self.client.post(reverse('listings:create'), {**form_data(), 'photos': [photo(f'{i}.jpg') for i in range(3)]})
        self.assertContains(r, '2 photos maximum')
        # more files than DATA_UPLOAD_MAX_NUMBER_FILES never reach the form
        r = self.client.post(reverse('listings:create'), {**form_data(), 'photos': [photo(f'{i}.jpg') for i in range(6)]})
        self.assertEqual(r.status_code, 400)
        tiny = SimpleUploadedFile('t.jpg', jpeg(size=(50, 50)))
        r = self.client.post(reverse('listings:create'), {**form_data(), 'photos': [tiny]})
        self.assertContains(r, 'trop petite')
        self.assertFalse(Listing.objects.exists())

    def test_title_cannot_impersonate_carthex(self):
        self.login(seller())
        r = self.client.post(reverse('listings:create'), {**form_data(title='CartheX Officiel promo'), 'photos': [photo()]})
        self.assertContains(r, 'annonce officielle')

    def test_daily_publish_limit(self):
        self.login(seller())
        with self.settings(LISTING_LIMITS={'per_user_day': 1}):
            self.client.post(reverse('listings:create'), {**form_data(), 'photos': [photo()]})
            self.client.post(reverse('listings:create'), {**form_data(), 'photos': [photo()]})
        self.assertEqual(Listing.objects.count(), 1)

    def test_edit_only_owner_and_only_while_on_sale(self):
        s = seller()
        x = listing(s)
        self.login(seller('other'))
        self.assertEqual(self.client.get(reverse('listings:edit', args=[x.pk])).status_code, 404)
        self.login(s)
        self.client.post(reverse('listings:edit', args=[x.pk]), form_data(price='900'))
        x.refresh_from_db()
        self.assertEqual(x.price, 900)
        Listing.objects.filter(pk=x.pk).update(status='reserved')
        self.client.post(reverse('listings:edit', args=[x.pk]), form_data(price='10'))
        x.refresh_from_db()
        self.assertEqual(x.price, 900)  # the buyer's price never moves

    def test_archive_and_republish(self):
        s = self.login(seller())
        x = listing(s)
        self.client.post(reverse('listings:archive', args=[x.pk]))
        x.refresh_from_db()
        self.assertEqual(x.status, 'archived')
        self.client.post(reverse('listings:republish', args=[x.pk]))
        x.refresh_from_db()
        self.assertEqual(x.status, 'active')


class CatalogueTests(Base):
    def setUp(self):
        self.s = seller()
        self.phone = listing(self.s, 'iPhone 12 bleu', '1350', 'Gafsa')
        self.bike = listing(self.s, 'Vélo VTT rouge', '520', 'Sfax', cat='sport')

    def get(self, **params):
        return self.client.get(reverse('listings:catalogue'), params)

    def test_lists_public_only(self):
        hidden = listing(self.s, 'Annonce masquée', status='hidden')
        archived = listing(self.s, 'Annonce archivée', status='archived')
        sold = listing(self.s, 'Annonce vendue', status='sold')
        unverified = listing(seller('pending', status='pending'), 'Vendeur pas vérifié')
        r = self.get()
        self.assertContains(r, 'iPhone 12 bleu')
        for x in (hidden, archived, sold, unverified):
            self.assertNotContains(r, x.title)
        self.s.is_active = False
        self.s.save()
        self.assertNotContains(self.get(), 'iPhone 12 bleu')

    def test_search_and_filters(self):
        self.assertContains(self.get(q='iphone'), 'iPhone 12 bleu')
        self.assertNotContains(self.get(q='iphone'), 'Vélo VTT')
        self.assertNotContains(self.get(ville='Gafsa'), 'Vélo VTT')
        self.assertNotContains(self.get(categorie='sport'), 'iPhone 12')
        r = self.get(prix_max='600')
        self.assertContains(r, 'Vélo VTT')
        self.assertNotContains(r, 'iPhone 12 bleu')
        r = self.get(tri='price_asc')
        self.assertLess(r.content.index(b'V\xc3\xa9lo VTT'), r.content.index(b'iPhone 12 bleu'))

    def test_bad_filters_are_ignored(self):
        r = self.get(prix_min='abc', categorie='nope', ville='Paris', tri='DROP', page='999')
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'iPhone 12 bleu')

    def test_detail_visibility(self):
        self.assertEqual(self.client.get(self.phone.get_absolute_url()).status_code, 200)
        Listing.objects.filter(pk=self.phone.pk).update(status='hidden')
        self.assertEqual(self.client.get(self.phone.get_absolute_url()).status_code, 404)
        self.login(self.s)
        self.assertContains(self.client.get(self.phone.get_absolute_url()), 'retirée par la modération')
        self.login(user('mod', role=User.Role.MODERATOR))
        self.assertEqual(self.client.get(self.phone.get_absolute_url()).status_code, 200)

    def test_home_feeds(self):
        self.assertContains(self.client.get('/'), 'Dernières annonces')
        self.login(user('amina'))
        r = self.client.get('/')
        self.assertContains(r, 'Nouveautés')
        self.assertContains(r, 'Près de chez vous, à Gafsa')
        self.assertContains(r, 'iPhone 12 bleu')


class SocialTests(Base):
    def setUp(self):
        self.s = seller()
        self.x = listing(self.s)

    def test_like_toggle(self):
        u = self.login(user('amina'))
        url = reverse('listings:like', args=[self.x.pk])
        self.client.post(url)
        self.assertTrue(Like.objects.filter(user=u, listing=self.x).exists())
        self.client.post(url)
        self.assertFalse(Like.objects.exists())

    def test_like_needs_login_and_post(self):
        url = reverse('listings:like', args=[self.x.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(Like.objects.exists())
        self.login(user('amina'))
        self.assertEqual(self.client.get(url).status_code, 405)

    def test_next_cannot_redirect_off_site(self):
        self.login(user('amina'))
        r = self.client.post(reverse('listings:like', args=[self.x.pk]), {'next': 'https://evil.example/'})
        self.assertEqual(r['Location'], self.x.get_absolute_url())

    def test_comment_rules(self):
        url = reverse('listings:comment', args=[self.x.pk])
        self.login(user('nophone', verified=False))
        self.client.post(url, {'body': 'Toujours dispo ?'})
        self.assertFalse(Comment.objects.exists())
        a = self.login(user('amina'))
        self.client.post(url, {'body': 'Toujours dispo ?‮'})
        c = Comment.objects.get()
        self.assertEqual((c.author, c.body), (a, 'Toujours dispo ?'))
        self.login(self.s)
        self.client.post(url, {'body': 'Oui !'})
        r = self.client.get(self.x.get_absolute_url())
        self.assertContains(r, 'Vendeur')

    def test_comment_rate_limit(self):
        self.login(user('amina'))
        with self.settings(COMMENT_LIMITS={'per_user_10min': 2}):
            for i in range(4):
                self.client.post(reverse('listings:comment', args=[self.x.pk]), {'body': f'Question {i}'})
        self.assertEqual(Comment.objects.count(), 2)

    def test_only_author_deletes_and_hidden_not_shown(self):
        a = user('amina')
        c = Comment.objects.create(listing=self.x, author=a, body='Spam spam')
        self.login(user('other'))
        self.assertEqual(self.client.post(reverse('listings:comment_delete', args=[c.pk])).status_code, 404)
        Comment.objects.filter(pk=c.pk).update(hidden=True)
        self.assertNotContains(self.client.get(self.x.get_absolute_url()), 'Spam spam')
        self.login(a)
        self.client.post(reverse('listings:comment_delete', args=[c.pk]))
        self.assertFalse(Comment.objects.exists())

    def test_favorites_page(self):
        u = self.login(user('amina'))
        Like.objects.create(user=u, listing=self.x)
        self.assertContains(self.client.get(reverse('listings:favorites')), self.x.title)
