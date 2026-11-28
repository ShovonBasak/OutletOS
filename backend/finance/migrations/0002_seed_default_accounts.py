import datetime
from django.db import migrations


DEFAULTS = [
    {"account_type": "CASH", "name": "Shop Cash", "provider": ""},
    {"account_type": "SUPPLIER_CREDIT", "name": "CP Supplier Credit", "provider": "CP/NKG"},
]


def seed_accounts(apps, schema_editor):
    """Upgrade helper for the one pre-existing single-outlet database this
    project started from — never meant to fire on a database with no outlet
    of its own to seed for. Without the outlet guard, every FRESH database
    build (every test run's from-scratch test DB included) got a phantom
    "Shop Cash"/"CP Supplier Credit" pair with no owning organization at
    all (organization wasn't added to this model until migration 0006) —
    later backfilled (0007) onto whichever org happened to be named
    "cp-five-star". That phantom, unscoped account then silently absorbed
    ledger postings from any code path that queried FinancialAccount without
    an organization filter, masking a real cross-organization bug in
    closing/services.py for a long time (a test asserting its own org's cash
    balance kept "passing" because the money was quietrly posted to this
    phantom account instead of leaking, not because the code was correct)."""
    FinancialAccount = apps.get_model("finance", "FinancialAccount")
    Outlet = apps.get_model("catalog", "Outlet")

    if FinancialAccount.objects.exists():
        return

    outlet = Outlet.objects.first()
    if outlet is None:
        return
    opening_date = datetime.date(2026, 7, 1)

    for d in DEFAULTS:
        FinancialAccount.objects.create(
            outlet=outlet,
            account_type=d["account_type"],
            name=d["name"],
            provider=d["provider"],
            opening_balance=0,
            opening_balance_date=opening_date,
            is_active=True,
        )


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0001_initial"),
        ("catalog", "0007_ingredient_group"),
    ]

    operations = [
        migrations.RunPython(seed_accounts, migrations.RunPython.noop),
    ]
