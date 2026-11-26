from django.db import migrations

CATEGORIES = [
    ('Téléphones & tablettes', 'telephones'),
    ('Informatique', 'informatique'),
    ('Électroménager', 'electromenager'),
    ('Maison & meubles', 'maison'),
    ('Mode & accessoires', 'mode'),
    ('Bébé & enfants', 'enfants'),
    ('Sport & loisirs', 'sport'),
    ('Auto & moto (pièces)', 'auto'),
    ('Autres', 'autres'),
]


def add(apps, schema_editor):
    Category = apps.get_model('listings', 'Category')
    for i, (name, slug) in enumerate(CATEGORIES):
        Category.objects.get_or_create(slug=slug, defaults={'name': name, 'position': i})


class Migration(migrations.Migration):
    dependencies = [('listings', '0001_initial')]
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
