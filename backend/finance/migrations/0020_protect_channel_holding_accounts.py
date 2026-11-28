"""The per-outlet channel holding accounts (Foodpanda Holding, Pathao
Holding, …) are just as mandatory/auto-managed as Owner Cash, Shop Cash, and
CP Supplier Credit — all five are seeded automatically the moment an outlet
exists (finance.services.seed_default_accounts_for_outlet) and none of them
is something an owner creates or configures by hand. They just hadn't been
marked `is_protected` yet (only the three cash/credit accounts were, back
when holding accounts were still shared at the organization level instead of
per-outlet — see 0017_protect_core_accounts, predating 0019's split).

Marking them protected keeps them consistent with the other mandatory
accounts: hidden from the organization-wide Manage accounts screen (which
now only shows shared + custom accounts) and shown instead on each outlet's
own Accounts page, where the mandatory per-outlet accounts are managed.
"""
from django.db import migrations


def protect_holding_accounts(apps, schema_editor):
    ChannelHoldingAccount = apps.get_model("sales", "ChannelHoldingAccount")
    account_ids = ChannelHoldingAccount.objects.values_list("account_id", flat=True)
    FinancialAccount = apps.get_model("finance", "FinancialAccount")
    FinancialAccount.objects.filter(id__in=list(account_ids)).update(is_protected=True)


def unprotect_holding_accounts(apps, schema_editor):
    ChannelHoldingAccount = apps.get_model("sales", "ChannelHoldingAccount")
    account_ids = ChannelHoldingAccount.objects.values_list("account_id", flat=True)
    FinancialAccount = apps.get_model("finance", "FinancialAccount")
    FinancialAccount.objects.filter(id__in=list(account_ids)).update(is_protected=False)


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0019_split_core_accounts_per_outlet"),
        ("sales", "0013_channelholdingaccount"),
    ]

    operations = [
        migrations.RunPython(protect_holding_accounts, unprotect_holding_accounts),
    ]
