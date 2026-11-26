"""Demo data for a local presentation: an admin account, staff, sellers, listings, orders, reviews.

    python manage.py seed_demo                      # prints the generated passwords
    python manage.py seed_demo --password "MyPass!2026"

Refuses to run with DJANGO_DEBUG=0 unless --force: this must never fill a real database.
"""
import io
import math
import random
import secrets
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from listings.images import save_photos
from listings.models import Category, Comment, Like, Listing
from orders.models import Order, Review
from sellers.models import SellerProfile, VerificationEvent

PALETTE = [(31, 107, 79), (12, 59, 46), (191, 230, 203), (217, 154, 30), (29, 79, 145), (163, 34, 26), (90, 90, 96)]

ITEMS = [
    # (category slug, title, price, condition, city, drawing, description)
    ('telephones', 'iPhone 12, 128 Go, bleu', '1350', 'good', 'Gafsa', 'phone',
     'Batterie à 86 %, Face ID parfait, écran sans rayure (toujours sous verre trempé). Vendu avec sa coque et le câble.'),
    ('telephones', 'Samsung Galaxy A54 5G, comme neuf', '890', 'like_new', 'Tunis', 'phone',
     'Acheté il y a 6 mois, facture disponible. Double SIM, 256 Go. Boîte d’origine et chargeur rapide.'),
    ('informatique', 'Lenovo ThinkPad T480, i5, 16 Go RAM', '1150', 'good', 'Sfax', 'laptop',
     'SSD 512 Go, Windows 11, clavier rétroéclairé. Petites traces d’usage sur le capot, rien à l’écran.'),
    ('informatique', 'Écran Dell 24 pouces Full HD', '320', 'like_new', 'Gafsa', 'screen',
     'Dalle IPS, pied réglable, câble HDMI fourni. Aucun pixel mort.'),
    ('electromenager', 'Machine à café expresso Delonghi', '260', 'good', 'Sousse', 'kettle',
     'Fonctionne parfaitement, détartrée la semaine dernière. Buse à lait incluse.'),
    ('electromenager', 'Climatiseur 12000 BTU, inverter', '1480', 'fair', 'Gafsa', 'box',
     'Deux étés d’utilisation, froid et chaud. Télécommande d’origine. À démonter sur place (aide possible).'),
    ('maison', 'Canapé 3 places en lin, beige', '950', 'good', 'Ariana', 'sofa',
     'Housses lavables, structure solide. Non-fumeur, sans animaux. Dimensions 210 × 90 cm.'),
    ('maison', 'Table basse en bois massif', '240', 'like_new', 'Nabeul', 'table',
     'Bois d’olivier, fabrication artisanale de Sfax. 100 × 55 cm.'),
    ('mode', 'Veste en cuir homme, taille L', '180', 'good', 'Tunis', 'shirt',
     'Cuir véritable, doublure intacte. Portée une saison.'),
    ('mode', 'Sac à main tissé main, Nabeul', '95', 'new', 'Nabeul', 'bag',
     'Neuf, jamais servi. Alfa tressé et cuir, fait main par une artisane de Nabeul.'),
    ('enfants', 'Poussette compacte, pliage une main', '310', 'good', 'Monastir', 'stroller',
     'Utilisée pour un seul enfant, roues en bon état, habillage pluie inclus.'),
    ('sport', 'Vélo VTT 27,5 pouces, 21 vitesses', '520', 'good', 'Gafsa', 'bike',
     'Révisé chez un réparateur en mars : freins et chaîne neufs. Taille M (1,65 – 1,80 m).'),
    ('sport', 'Haltères réglables 2 × 20 kg', '210', 'like_new', 'Sfax', 'dumbbell',
     'Avec la mallette. Idéal pour s’entraîner à la maison.'),
    ('auto', 'Jantes alu 15 pouces (lot de 4)', '600', 'fair', 'Kairouan', 'wheel',
     'Entraxe 4×100, compatibles Clio, Polo, i20. Quelques éraflures de trottoir.'),
    ('telephones', 'iPad 9e génération, 64 Go', '780', 'like_new', 'Gafsa', 'tablet',
     'Wi-Fi, gris sidéral. Toujours dans son étui, batterie excellente.'),
    ('autres', 'Guitare classique Yamaha C40', '230', 'good', 'Bizerte', 'guitar',
     'Cordes changées récemment, housse offerte. Parfaite pour débuter.'),
]


def _draw(kind, seed):
    """A clean product illustration (vector shapes) so the demo has photos without downloads."""
    from PIL import Image, ImageDraw, ImageFilter

    rnd = random.Random(seed)
    W, H = 1200, 900
    c1 = rnd.choice(PALETTE)
    bg_top, bg_bot = (247, 250, 248), tuple(min(255, int(v * 0.12 + 222)) for v in c1)
    img = Image.new('RGB', (W, H), bg_top)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(bg_top[i] * (1 - t) + bg_bot[i] * t) for i in range(3)))
    shadow = Image.new('L', (W, H), 0)
    ImageDraw.Draw(shadow).ellipse((W * 0.22, H * 0.78, W * 0.78, H * 0.86), fill=90)
    img.paste((40, 60, 50), mask=shadow.filter(ImageFilter.GaussianBlur(28)))
    d = ImageDraw.Draw(img)
    ink, dark, light = c1, (28, 34, 31), (235, 240, 237)
    cx, cy = W // 2, H // 2 - 20
    if kind in ('phone', 'tablet'):
        w, h = (300, 560) if kind == 'phone' else (520, 640)
        d.rounded_rectangle((cx - w // 2, cy - h // 2, cx + w // 2, cy + h // 2), 48, fill=dark)
        d.rounded_rectangle((cx - w // 2 + 18, cy - h // 2 + 18, cx + w // 2 - 18, cy + h // 2 - 18), 34, fill=ink)
        for i in range(4):
            d.rounded_rectangle((cx - w // 2 + 50 + i * (w - 100) // 4, cy - h // 2 + 70, cx - w // 2 + 40 + (i + 1) * (w - 100) // 4, cy - h // 2 + 70 + (w - 100) // 4 - 10), 14, fill=light)
        d.rounded_rectangle((cx - 50, cy - h // 2 + 30, cx + 50, cy - h // 2 + 44), 7, fill=dark)
    elif kind in ('laptop', 'screen'):
        d.rounded_rectangle((cx - 360, cy - 250, cx + 360, cy + 170), 24, fill=dark)
        d.rounded_rectangle((cx - 334, cy - 226, cx + 334, cy + 146), 12, fill=ink)
        d.rectangle((cx - 300, cy - 190, cx - 40, cy - 40), fill=light)
        d.rectangle((cx + 10, cy - 190, cx + 300, cy - 150), fill=light)
        d.rectangle((cx + 10, cy - 120, cx + 230, cy - 100), fill=light)
        if kind == 'laptop':
            d.polygon([(cx - 420, cy + 200), (cx + 420, cy + 200), (cx + 380, cy + 170), (cx - 380, cy + 170)], fill=(70, 78, 74))
        else:
            d.rectangle((cx - 30, cy + 170, cx + 30, cy + 260), fill=dark)
            d.rounded_rectangle((cx - 160, cy + 250, cx + 160, cy + 280), 12, fill=dark)
    elif kind == 'sofa':
        d.rounded_rectangle((cx - 420, cy - 120, cx + 420, cy + 110), 60, fill=ink)
        d.rounded_rectangle((cx - 470, cy - 40, cx - 340, cy + 170), 50, fill=tuple(max(0, v - 25) for v in ink))
        d.rounded_rectangle((cx + 340, cy - 40, cx + 470, cy + 170), 50, fill=tuple(max(0, v - 25) for v in ink))
        d.rounded_rectangle((cx - 350, cy + 40, cx + 350, cy + 170), 30, fill=tuple(min(255, v + 25) for v in ink))
        for x in (cx - 380, cx + 360):
            d.rectangle((x, cy + 170, x + 20, cy + 230), fill=dark)
    elif kind == 'table':
        d.rounded_rectangle((cx - 420, cy - 40, cx + 420, cy + 20), 16, fill=(150, 100, 60))
        for x in (cx - 380, cx + 340):
            d.rectangle((x, cy + 20, x + 40, cy + 230), fill=(120, 80, 48))
    elif kind == 'bike':
        for x in (cx - 260, cx + 260):
            d.ellipse((x - 190, cy - 30, x + 190, cy + 350), outline=dark, width=26)
            d.ellipse((x - 18, cy + 142, x + 18, cy + 178), fill=dark)
        pts = [(cx - 260, cy + 160), (cx - 40, cy + 160), (cx + 120, cy - 60), (cx - 120, cy - 60), (cx - 260, cy + 160)]
        d.line(pts, fill=ink, width=26, joint='curve')
        d.line([(cx - 40, cy + 160), (cx - 120, cy - 60)], fill=ink, width=26)
        d.line([(cx + 120, cy - 60), (cx + 260, cy + 160)], fill=ink, width=26)
        d.line([(cx + 120, cy - 60), (cx + 100, cy - 140), (cx + 180, cy - 150)], fill=dark, width=20)
        d.rounded_rectangle((cx - 170, cy - 110, cx - 60, cy - 80), 14, fill=dark)
    elif kind == 'wheel':
        for i, x in enumerate((cx - 220, cx + 220)):
            d.ellipse((x - 220, cy - 220, x + 220, cy + 220), fill=dark)
            d.ellipse((x - 150, cy - 150, x + 150, cy + 150), fill=(205, 210, 208))
            for k in range(5):
                a = k * 2 * math.pi / 5 + i
                d.line([(x, cy), (x + 140 * math.cos(a), cy + 140 * math.sin(a))], fill=(140, 146, 143), width=34)
            d.ellipse((x - 40, cy - 40, x + 40, cy + 40), fill=ink)
    elif kind == 'shirt':
        d.polygon([(cx - 140, cy - 260), (cx - 360, cy - 160), (cx - 300, cy - 10), (cx - 220, cy - 50), (cx - 220, cy + 280),
                   (cx + 220, cy + 280), (cx + 220, cy - 50), (cx + 300, cy - 10), (cx + 360, cy - 160), (cx + 140, cy - 260)], fill=(70, 45, 30))
        d.polygon([(cx - 140, cy - 260), (cx, cy - 120), (cx + 140, cy - 260)], fill=(40, 26, 18))
        d.line([(cx, cy - 120), (cx, cy + 280)], fill=(40, 26, 18), width=8)
    elif kind == 'bag':
        d.arc((cx - 180, cy - 330, cx + 180, cy + 10), 180, 360, fill=(120, 80, 48), width=30)
        d.rounded_rectangle((cx - 300, cy - 160, cx + 300, cy + 260), 40, fill=(214, 182, 120))
        for y in range(cy - 130, cy + 250, 36):
            d.line([(cx - 280, y), (cx + 280, y)], fill=(190, 150, 90), width=10)
        d.rounded_rectangle((cx - 300, cy - 160, cx + 300, cy - 90), 30, fill=(120, 80, 48))
    elif kind == 'stroller':
        d.pieslice((cx - 300, cy - 300, cx + 200, cy + 200), 180, 360, fill=ink)
        d.rounded_rectangle((cx - 300, cy - 50, cx + 200, cy + 80), 50, fill=tuple(min(255, v + 30) for v in ink))
        d.line([(cx + 200, cy - 50), (cx + 330, cy - 250)], fill=dark, width=22)
        for x in (cx - 220, cx + 120):
            d.ellipse((x - 80, cy + 140, x + 80, cy + 300), outline=dark, width=24)
    elif kind == 'dumbbell':
        for y in (cy - 120, cy + 120):
            d.rounded_rectangle((cx - 300, y - 22, cx + 300, y + 22), 20, fill=(150, 155, 152))
            for x in (cx - 300, cx + 200):
                d.rounded_rectangle((x, y - 110, x + 100, y + 110), 24, fill=dark)
    elif kind == 'guitar':
        d.ellipse((cx - 260, cy - 20, cx + 160, cy + 340), fill=(185, 120, 60))
        d.ellipse((cx - 200, cy - 220, cx + 100, cy + 70), fill=(185, 120, 60))
        d.ellipse((cx - 100, cy + 60, cx, cy + 160), fill=dark)
        d.line([(cx - 50, cy + 110), (cx + 330, cy - 330)], fill=(90, 60, 32), width=40)
        d.rounded_rectangle((cx + 300, cy - 400, cx + 380, cy - 310), 16, fill=(60, 40, 22))
    elif kind == 'kettle':
        d.rounded_rectangle((cx - 230, cy - 250, cx + 230, cy + 260), 50, fill=(60, 64, 62))
        d.rounded_rectangle((cx - 190, cy - 210, cx + 190, cy - 60), 24, fill=ink)
        d.rounded_rectangle((cx - 90, cy + 20, cx + 90, cy + 70), 14, fill=(160, 164, 162))
        d.rounded_rectangle((cx - 120, cy + 150, cx + 120, cy + 230), 16, fill=(30, 32, 31))
        d.rounded_rectangle((cx - 60, cy + 90, cx + 60, cy + 160), 20, fill=light)
    else:  # box (air conditioner)
        d.rounded_rectangle((cx - 440, cy - 150, cx + 440, cy + 120), 40, fill=(245, 247, 246), outline=(200, 206, 203), width=6)
        for y in range(cy + 40, cy + 110, 18):
            d.line([(cx - 380, y), (cx + 380, y)], fill=(200, 206, 203), width=6)
        d.ellipse((cx + 340, cy - 110, cx + 370, cy - 80), fill=ink)
    out = io.BytesIO()
    img.save(out, format='JPEG', quality=88)
    return out.getvalue()


def _photos(kind, seed, n=2):
    from django.core.files.uploadedfile import SimpleUploadedFile
    from listings.images import process_photo
    return [process_photo(SimpleUploadedFile('photo.jpg', _draw(kind, seed + i))) for i in range(n)]


class Command(BaseCommand):
    help = 'Create an admin account and demo data (sellers, listings, orders, comments, reviews).'

    def add_arguments(self, parser):
        parser.add_argument('--password', help='Password for every demo account (default: generated and printed).')
        parser.add_argument('--force', action='store_true', help='Allow running with DEBUG off.')

    def handle(self, *args, password=None, force=False, **opts):
        if not settings.DEBUG and not force:
            raise CommandError('Refusing to seed demo data with DJANGO_DEBUG=0 (use --force on a throwaway database only).')
        if User.objects.filter(username='admin').exists():
            raise CommandError('Demo data already present (user "admin" exists).')
        password = password or secrets.token_urlsafe(12)
        now = timezone.now()
        with transaction.atomic():
            admin = User.objects.create_superuser('admin', 'admin@carthex.tn', password, city='Gafsa')
            mod = User.objects.create_user('moderatrice', password=password, phone='+21698100001', phone_verified=True,
                                           role=User.Role.MODERATOR, city='Gafsa')
            agent = User.objects.create_user('agent.cod', password=password, phone='+21698100002', phone_verified=True,
                                             role=User.Role.AGENT, city='Gafsa')
            sellers = []
            for i, (u, name, city, bio) in enumerate([
                ('sami', 'Sami Électronique', 'Gafsa', 'Téléphones et informatique d’occasion, testés avant la vente.'),
                ('leila', 'Leila Maison', 'Nabeul', 'Déco, meubles et artisanat du Cap Bon.'),
                ('karim', 'Karim Sport', 'Sfax', 'Vélos, fitness et pièces auto.'),
            ]):
                s = User.objects.create_user(u, password=password, phone=f'+2162200010{i}', phone_verified=True, city=city,
                                             first_name=name.split()[0])
                p = SellerProfile.objects.create(user=s, display_name=name, bio=bio, status=SellerProfile.Status.APPROVED)
                VerificationEvent.objects.create(profile=p, kind='submitted', actor=s)
                VerificationEvent.objects.create(profile=p, kind='approved', actor=mod)
                sellers.append(s)
            buyers = [User.objects.create_user(u, password=password, phone=f'+2165500020{i}', phone_verified=True, city=c,
                                               first_name=f)
                      for i, (u, c, f) in enumerate([('amina', 'Gafsa', 'Amina'), ('youssef', 'Tunis', 'Youssef'),
                                                     ('nour', 'Sousse', 'Nour')])]
            # someone waiting for review, someone who has not verified the phone yet
            hedi = User.objects.create_user('hedi', password=password, phone='+21655000300', phone_verified=True, city='Gafsa')
            p = SellerProfile.objects.create(user=hedi, display_name='Hédi Brocante', status=SellerProfile.Status.PENDING)
            VerificationEvent.objects.create(profile=p, kind='submitted', actor=hedi)
            User.objects.create_user('nouveau', password=password, phone='+21655000301', phone_verified=False, city='Gafsa')

            cats = {c.slug: c for c in Category.objects.all()}
            owner_of = {'telephones': 0, 'informatique': 0, 'electromenager': 1, 'maison': 1, 'mode': 1,
                        'enfants': 1, 'sport': 2, 'auto': 2, 'autres': 2}
            listings = []
            for i, (cat, title, price, cond, city, kind, desc) in enumerate(ITEMS):
                seller = sellers[owner_of[cat]]
                x = Listing.objects.create(seller=seller, title=title, description=desc, category=cats[cat], condition=cond,
                                           price=Decimal(price), city=city)
                save_photos(x, _photos(kind, i * 7, 2 if i % 3 else 3))
                Listing.objects.filter(pk=x.pk).update(created_at=now - timedelta(hours=6 * i + 2))
                listings.append(x)

            rnd = random.Random(42)
            for b in buyers + [mod]:
                for x in rnd.sample(listings, 6):
                    Like.objects.get_or_create(user=b, listing=x)
            Comment.objects.create(listing=listings[0], author=buyers[0], body='Bonjour, la batterie tient combien de temps en usage normal ?')
            Comment.objects.create(listing=listings[0], author=sellers[0], body='Bonjour Amina, une journée complète sans problème. Je peux vous envoyer une capture de l’état de la batterie.')
            Comment.objects.create(listing=listings[6], author=buyers[1], body='Livraison possible vers Tunis ?')
            Comment.objects.create(listing=listings[6], author=sellers[1], body='Oui, par transporteur, les frais sont annoncés par l’agent CartheX au téléphone.')
            Comment.objects.create(listing=listings[11], author=buyers[2], body='Le vélo convient pour 1,75 m ?')

            def order(listing, buyer, steps):
                o = Order.reserve(listing, buyer, full_name=f'{buyer.first_name} Ben Salah', city=buyer.city if buyer.city in ('Gafsa', 'Tunis', 'Sousse') else 'Gafsa',
                                  address='12 rue de la République, cité Ennour', note='Appeler avant de passer')
                for actor, act in steps:
                    o.apply(actor, act, 'Démonstration' if act == 'cancel' else '')
                return o

            order(listings[3], buyers[0], [])                                      # pending: agent must call
            order(listings[8], buyers[1], [])                                      # pending
            order(listings[12], buyers[2], [(agent, 'confirm')])                   # confirmed: seller ships
            order(listings[4], buyers[0], [(agent, 'confirm'), (sellers[1], 'ship')])  # shipped
            d1 = order(listings[1], buyers[1], [(agent, 'confirm'), (sellers[0], 'ship'), (buyers[1], 'received')])
            d2 = order(listings[7], buyers[2], [(agent, 'confirm'), (sellers[1], 'ship'), (agent, 'deliver')])
            d3 = order(listings[13], buyers[0], [(agent, 'confirm'), (sellers[2], 'ship'), (buyers[0], 'received')])
            Review.objects.create(order=d1, author=buyers[1], seller=sellers[0], rating=5, comment='Téléphone conforme à la description, vendeur très réactif.')
            Review.objects.create(order=d2, author=buyers[2], seller=sellers[1], rating=4, comment='Belle table, livraison un peu longue mais bien emballée.')
            Review.objects.create(order=d3, author=buyers[0], seller=sellers[2], rating=5, comment='Jantes comme sur les photos. Merci !')
            # spread dates over two weeks so the dashboard charts have a shape
            for k, u in enumerate(User.objects.order_by('pk')):
                User.objects.filter(pk=u.pk).update(date_joined=now - timedelta(days=13 - (k % 14), hours=k))
            for k, o in enumerate(Order.objects.order_by('pk')):
                Order.objects.filter(pk=o.pk).update(created_at=now - timedelta(days=(k * 2) % 12, hours=k))

        self.stdout.write(self.style.SUCCESS('Demo data created.'))
        self.stdout.write(f'  Admin dashboard : admin / {password}  (super-administrateur, sans téléphone)')
        self.stdout.write(f'  Modératrice     : moderatrice / {password}')
        self.stdout.write(f'  Agent COD       : agent.cod / {password}')
        self.stdout.write(f'  Vendeurs        : sami, leila, karim / {password}')
        self.stdout.write(f'  Acheteurs       : amina, youssef, nour / {password}')
