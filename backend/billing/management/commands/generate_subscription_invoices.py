import calendar
from datetime import date

from django.core.management.base import BaseCommand

from billing.models import PricingSetting, SubscriptionInvoice
from catalog.models import Organization


class Command(BaseCommand):
    """Generate this month's SubscriptionInvoice for every billable
    organization, metered by however many outlets are currently active.

    Idempotent: re-running for a period that already has an invoice for an
    org is a no-op for that org (unique_together on organization+period_start).
    Intended to run once per month (cron/manual) — see billing/models.py for
    why outlet_count is counted fresh each time rather than tracked anywhere
    as a standing number.

    Usage: manage.py generate_subscription_invoices [--period YYYY-MM]
    """

    help = "Generate this month's metered subscription invoice for every active organization."

    def add_arguments(self, parser):
        parser.add_argument(
            "--period", help="Billing month as YYYY-MM (default: current month).",
        )

    def handle(self, *args, **options):
        period_arg = options.get("period")
        if period_arg:
            year, month = (int(p) for p in period_arg.split("-"))
        else:
            today = date.today()
            year, month = today.year, today.month

        period_start = date(year, month, 1)
        period_end = date(year, month, calendar.monthrange(year, month)[1])
        price_per_outlet = PricingSetting.current().price_per_outlet_bdt

        created, skipped_existing, skipped_no_outlets = 0, 0, 0

        orgs = Organization.objects.filter(is_active=True, is_channel_template=False)
        for org in orgs:
            if SubscriptionInvoice.objects.filter(organization=org, period_start=period_start).exists():
                skipped_existing += 1
                continue

            outlet_count = org.outlets.filter(is_active=True).count()
            if outlet_count == 0:
                # Still onboarding (no Outlet created yet) — nothing to bill.
                skipped_no_outlets += 1
                continue

            SubscriptionInvoice.objects.create(
                organization=org,
                period_start=period_start,
                period_end=period_end,
                outlet_count=outlet_count,
                price_per_outlet=price_per_outlet,
                amount=outlet_count * price_per_outlet,
            )
            created += 1

        self.stdout.write(self.style.SUCCESS(
            f"{period_start:%B %Y}: created {created} invoice(s), "
            f"{skipped_existing} already existed, {skipped_no_outlets} org(s) skipped (no active outlets)."
        ))
