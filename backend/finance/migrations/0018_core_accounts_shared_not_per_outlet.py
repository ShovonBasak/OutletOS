"""Owner Cash / Shop Cash / CP Supplier Credit were created tied to whichever
outlet existed when the onboarding wizard ran (FinancialAccountViewSet.
create_defaults), even though the rest of the system already treats them as
one shared, organization-wide account: is_primary_cash is unique per
ORGANIZATION (not per outlet — see FinancialAccountViewSet.partial_update),
and StaffCashView/stock-in "paid from account" both look up "the" primary
cash / supplier-credit account for the org with no outlet filter at all.

The practical effect for a multi-outlet org: any outlet other than the one
that happened to exist first could not see its own till or supplier-credit
account at all, once FinancialAccountViewSet started outlet-aware filtering.
create_defaults now creates these three shared (outlet=None) going forward;
this backfills every org that already has them tied to one outlet.
"""
from django.db import migrations

CORE_NAMES = ["Owner Cash", "Shop Cash", "CP Supplier Credit"]


def share_core_accounts(apps, schema_editor):
    FinancialAccount = apps.get_model("finance", "FinancialAccount")
    FinancialAccount.objects.filter(
        name__in=CORE_NAMES, is_protected=True, outlet__isnull=False,
    ).update(outlet=None)


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0017_protect_core_accounts"),
    ]

    operations = [
        migrations.RunPython(share_core_accounts, migrations.RunPython.noop),
    ]
