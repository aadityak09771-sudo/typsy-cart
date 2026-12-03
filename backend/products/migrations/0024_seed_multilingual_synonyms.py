from django.db import migrations

CORE_SYNONYMS = [
    ("onion", "onion, onions, pyaaz, pyaz, piaz, kanda, प्याज"),
    ("potato", "potato, potatoes, aloo, aalu, alu, आलू"),
    ("tomato", "tomato, tomatoes, tamatar, tamaatar, टमाटर"),
    ("milk", "milk, doodh, dudh, दूध"),
    ("rice", "rice, chawal, chaawal, basmati, चावल"),
    ("sugar", "sugar, chini, cheeni, चीनी"),
    ("flour", "flour, atta, aata, आटा"),
    ("oil", "oil, cooking oil, tel, तेल"),
    ("salt", "salt, namak, नमक"),
    ("butter", "butter, makhan, makkhan, मक्खन"),
    ("lentils", "lentils, dal, daal, दाल"),
    ("tea", "tea, chai, चाय"),
]


def seed_synonyms(apps, schema_editor):
    SearchSynonym = apps.get_model("products", "SearchSynonym")
    for canonical, aliases in CORE_SYNONYMS:
        SearchSynonym.objects.get_or_create(
            canonical_term=canonical,
            defaults={
                "aliases": aliases,
                "normalized_aliases": f"{canonical},{aliases}",
                "is_active": True,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("products", "0023_searchsynonym"),
    ]

    operations = [
        migrations.RunPython(seed_synonyms, reverse_code=migrations.RunPython.noop),
    ]
