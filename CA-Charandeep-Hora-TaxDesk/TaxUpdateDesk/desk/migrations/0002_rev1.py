from django.db import migrations, models

NEW = ["Hotels", "Trader", "Manufacturers", "Mining", "Service Provider", "Real Estate",
       "Restaurants", "Ecommerce", "Others"]
RENAMED = {"trader": "Trader", "manufacturer": "Manufacturers", "real estate": "Real Estate"}

def convert_industries(apps, schema_editor):
    """Replaces the old industry list, keeping each update's and client's classification."""
    Tag, Update, Client = (apps.get_model("desk", n) for n in ("Tag", "Update", "Client"))
    old = list(Tag.objects.all())
    if not old:
        return
    links = []
    for model, field in ((Update, "industries"), (Client, "profiles")):
        for obj in model.objects.all():
            names = {t.name for t in getattr(obj, field).all()}
            if names:
                links.append((obj, field, {n if n in NEW else RENAMED.get(n.lower(), "Others") for n in names}))
    Tag.objects.all().delete()
    tags = {n: Tag.objects.create(name=n) for n in NEW}
    for obj, field, names in links:
        getattr(obj, field).set([tags[n] for n in names])

class Migration(migrations.Migration):
    dependencies = [("desk", "0001_initial")]
    operations = [
        migrations.RenameField("userstate", "saved", "important"),
        migrations.AddField("userstate", "nickname", models.CharField(blank=True, max_length=80)),
        migrations.AlterModelOptions("tag", {"ordering": ["id"]}),
        migrations.AlterField("update", "authority", models.CharField("Source", max_length=20, choices=[
            (a, a) for a in ["CBDT", "CBIC", "GSTN", "GST Council", "Gazette", "PIB"]])),
        migrations.AlterField("update", "industries", models.ManyToManyField(blank=True, to="desk.tag", verbose_name="Industry")),
        migrations.AlterField("client", "profiles", models.ManyToManyField(blank=True, to="desk.tag", verbose_name="Industry")),
        migrations.RunPython(convert_industries, migrations.RunPython.noop),
    ]
