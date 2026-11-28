"""Reverses 0018: Owner Cash / Shop Cash / CP Supplier Credit (and each
Direct-to-account channel's holding account) are no longer shared across
every outlet in an organization — each outlet gets its own, created
automatically the moment it exists (see
finance.services.seed_default_accounts_for_outlet, called from
catalog.views.OutletViewSet.perform_create). Foodpanda/Pathao settle per
registered outlet, not once for the org, and is_primary_cash is now unique
per (organization, outlet) rather than per organization — see
FinancialAccountViewSet.partial_update.

Backfill for every organization that already has a shared (outlet=None) core
account or channel holding account:
  - The organization's FIRST outlet (lowest id — i.e. whichever existed
    first, keeping its real transaction history/balance intact) INHERITS the
    existing shared row by reassigning its `outlet` field — nothing is
    recreated or re-posted for it.
  - Every OTHER outlet in that organization gets a brand-new row of its own
    (opening balance 0 — there's no prior ledger history to attribute to an
    outlet that was sharing someone else's account until now).
  - STAFF role-access is granted on Shop Cash / CP Supplier Credit for every
    outlet's own row, matching what a newly-created outlet already gets.
  - Each Direct-to-account channel's existing `holding_account` is linked to
    the first outlet via ChannelHoldingAccount, and a fresh holding account +
    link is created for every other outlet.

A reverse migration isn't meaningful here (merging multiple outlets' real,
by-then-separately-posted-to accounts back into one shared row would be
lossy), so this is one-directional (RunPython.noop on reverse).
"""
from django.db import migrations

CORE_NAMES = ["Owner Cash", "Shop Cash", "CP Supplier Credit"]
STAFF_VISIBLE_NAMES = ["Shop Cash", "CP Supplier Credit"]


def split_per_outlet(apps, schema_editor):
    FinancialAccount = apps.get_model("finance", "FinancialAccount")
    AccountRoleAccess = apps.get_model("finance", "AccountRoleAccess")
    Outlet = apps.get_model("catalog", "Outlet")
    SalesChannel = apps.get_model("sales", "SalesChannel")
    ChannelHoldingAccount = apps.get_model("sales", "ChannelHoldingAccount")

    for account in FinancialAccount.objects.filter(name__in=CORE_NAMES, outlet__isnull=True):
        org = account.organization
        outlets = list(Outlet.objects.filter(organization=org).order_by("id"))
        if not outlets:
            continue
        first, rest = outlets[0], outlets[1:]

        account.outlet = first
        account.save(update_fields=["outlet"])
        if account.name in STAFF_VISIBLE_NAMES:
            AccountRoleAccess.objects.get_or_create(role="STAFF", account=account)

        for outlet in rest:
            new_account, created = FinancialAccount.objects.get_or_create(
                organization=org, outlet=outlet, account_type=account.account_type, name=account.name,
                defaults={
                    "provider": account.provider,
                    "opening_balance": 0,
                    "opening_balance_date": account.opening_balance_date,
                    "is_primary_cash": account.is_primary_cash,
                    "is_protected": account.is_protected,
                    "accepts_customer_payments": account.accepts_customer_payments,
                },
            )
            if created and new_account.name in STAFF_VISIBLE_NAMES:
                AccountRoleAccess.objects.get_or_create(role="STAFF", account=new_account)

    for channel in SalesChannel.objects.filter(
        settlement_type="DIRECT_TO_ACCOUNT", holding_account__isnull=False,
    ):
        org = channel.organization
        outlets = list(Outlet.objects.filter(organization=org).order_by("id"))
        if not outlets:
            continue
        first, rest = outlets[0], outlets[1:]

        holding = channel.holding_account
        if holding.outlet_id is None:
            holding.outlet = first
            holding.save(update_fields=["outlet"])
        ChannelHoldingAccount.objects.get_or_create(
            channel=channel, outlet=first, defaults={"account": holding},
        )

        for outlet in rest:
            if ChannelHoldingAccount.objects.filter(channel=channel, outlet=outlet).exists():
                continue
            new_holding, _ = FinancialAccount.objects.get_or_create(
                organization=org, outlet=outlet, account_type="SALES_CHANNEL",
                name=f"{channel.name} Holding",
                defaults={"opening_balance": 0, "opening_balance_date": holding.opening_balance_date},
            )
            ChannelHoldingAccount.objects.create(channel=channel, outlet=outlet, account=new_holding)


class Migration(migrations.Migration):

    dependencies = [
        ("finance", "0018_core_accounts_shared_not_per_outlet"),
        ("sales", "0013_channelholdingaccount"),
        ("catalog", "0019_tenantapplication_requested_outlet_count"),
    ]

    operations = [
        migrations.RunPython(split_per_outlet, migrations.RunPython.noop),
    ]
