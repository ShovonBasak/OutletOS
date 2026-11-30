"""StockInItem keeps just one total price per line now (final cost paid for
`confirmed_quantity`, tax/discount already included) instead of the full
sku_code/mrp/rate/total_amount/discount/sd_rate/sd_amount/vat_rate/vat_amount/
unit_price/line_total breakdown — see finance.services.seed_default_accounts_for_outlet's
neighbor, StockInRecordViewSet.approve, which no longer feeds any of this back into
PackDefinition.cost_per_pack either (that's now a separate, deliberate action only).

Backfill order: `total_price = line_total` when present (the after-tax total,
unaffected by discount/SD/VAT, the most accurate figure), else `unit_price *
confirmed_quantity` — the same preference order `_effective_cost_per_pack` used.
"""
from decimal import Decimal, InvalidOperation

from django.db import migrations, models


def backfill_total_price(apps, schema_editor):
    StockInItem = apps.get_model("stock", "StockInItem")
    for item in StockInItem.objects.all().only(
        "id", "line_total", "unit_price", "confirmed_quantity"
    ):
        if item.line_total is not None:
            total = item.line_total
        elif item.unit_price is not None:
            try:
                total = (item.unit_price * item.confirmed_quantity).quantize(Decimal("0.01"))
            except InvalidOperation:
                total = None
        else:
            total = None
        if total is not None:
            StockInItem.objects.filter(pk=item.pk).update(total_price=total)


def noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('stock', '0012_stockinslipimage'),
    ]

    operations = [
        migrations.AddField(
            model_name='stockinitem',
            name='total_price',
            field=models.DecimalField(blank=True, decimal_places=2, max_digits=12, null=True),
        ),
        migrations.RunPython(backfill_total_price, noop),
        migrations.RemoveField(
            model_name='stockinitem',
            name='discount',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='line_total',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='mrp',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='rate',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='sd_amount',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='sd_rate',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='sku_code',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='total_amount',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='unit_price',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='vat_amount',
        ),
        migrations.RemoveField(
            model_name='stockinitem',
            name='vat_rate',
        ),
    ]
