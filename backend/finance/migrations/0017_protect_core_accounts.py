"""Mark existing core accounts (Owner Cash, Shop Cash, CP Supplier Credit —
and the old "Supplier Credit" name, in case a pre-rename org still has it)
as is_protected=True.

New orgs get this via FinancialAccountViewSet.create_defaults; this
backfills every org that already existed before is_protected was added, so
owners can't accidentally delete the accounts their daily operations and
COGS/supplier-purchase accounting depend on.
"""
from django.db import migrations

CORE_NAMES = ["Owner Cash", "Shop Cash", "CP Supplier Credit", "Supplier Credit"]


def protect_core_accounts(apps, schema_editor):
    FinancialAccount = apps.get_model("finance", "FinancialAccount")
    FinancialAccount.objects.filter(name__in=CORE_NAMES).update(is_protected=True)


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0016_financialaccount_is_protected"),
    ]

    operations = [
        migrations.RunPython(protect_core_accounts, migrations.RunPython.noop),
    ]
