from binascii import unhexlify

from django.db import migrations

from apps.accounts import chiffrement_totp


def chiffrer(apps, schema_editor):
    for appareil in apps.get_model("otp_totp", "TOTPDevice").objects.all():
        if not chiffrement_totp.est_chiffre(appareil.key):
            appareil.key = chiffrement_totp.chiffrer(
                unhexlify(appareil.key), appareil.user_id
            )
            appareil.save(update_fields=["key"])


def dechiffrer(apps, schema_editor):
    for appareil in apps.get_model("otp_totp", "TOTPDevice").objects.all():
        if chiffrement_totp.est_chiffre(appareil.key):
            appareil.key = chiffrement_totp.dechiffrer(
                appareil.key, appareil.user_id
            ).hex()
            appareil.save(update_fields=["key"])


class Migration(migrations.Migration):
    dependencies = [("accounts", "0002_sessionrevoquee_appareiltotp")]

    operations = [migrations.RunPython(chiffrer, dechiffrer)]
