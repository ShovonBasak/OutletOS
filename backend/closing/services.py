"""Derivation logic for daily closing (walk-in sales + flags + app_channel_sold)."""
from collections import defaultdict
from decimal import Decimal

from sales.models import SalesChannel, SettlementType
from sales.pricing import resolve_price
from .models import (
    ChannelSettlement,
    ClosingStatus,
    DailyClosing,
    DailyClosingSalesLine,
    DailyClosingStockCount,
    LineSource,
    PaymentEntry,
    SettlementStatus,
)


def _walk_in_channel():
    return SalesChannel.objects.filter(name__iexact="Walk-in").first()


def recompute_closing(closing):
    """Re-derive app_channel_sold, flags, and the SYSTEM_DERIVED Walk-in lines.

    Idempotent: safe to call after each step (stock count, online sell). Walk-in
    quantity for each product = derived_walkin_sold when > 0.
    """
    from stock.models import DisplayStock

    walk_in = _walk_in_channel()

    # Fetch stock counts fresh, once, bypassing whatever prefetch cache `closing`
    # may be carrying. `closing` is typically fetched via a queryset that
    # prefetches `stock_counts` at the START of the request (see
    # DailyClosingViewSet.queryset) — if a caller (e.g. the stock-count action)
    # mutates and saves an individual DailyClosingStockCount row and THEN calls
    # this function in the same request, `closing.stock_counts.all()` would
    # transparently return that stale prefetched cache instead of hitting the
    # DB, silently recomputing (and re-persisting) the flag and the walk-in
    # revenue line from the pre-save values.
    counts = list(
        DailyClosingStockCount.objects.filter(daily_closing=closing).select_related("product")
    )

    # For DRAFT closings, keep available_pieces in sync with DisplayStock for prep
    # products. Non-prep products have their available_pieces set by the stock-count
    # step (day-start + stock-in formula) and their DisplayStock is set to `remains`
    # by _initialize_direct_stock — touching those would corrupt the formula.
    if closing.status == ClosingStatus.DRAFT:
        for count in counts:
            if not count.product.requires_preparation:
                continue
            ds = DisplayStock.objects.filter(
                outlet=closing.outlet, product=count.product
            ).first()
            if ds is not None and ds.pieces_available != count.available_pieces:
                count.available_pieces = ds.pieces_available
                count.save(update_fields=["available_pieces"])

    # Sum app-channel quantities (everything except Walk-in) per product.
    app_sold = defaultdict(int)
    for line in closing.sales_lines.select_related("channel").exclude(
        source=LineSource.SYSTEM_DERIVED
    ):
        if walk_in and line.channel_id == walk_in.id:
            continue
        app_sold[line.product_id] += line.quantity_sold

    # Update each stock count's app_channel_sold + flag.
    for count in counts:
        count.app_channel_sold = app_sold.get(count.product_id, 0)
        count.recompute_flag()
        count.save(update_fields=["app_channel_sold", "flag"])

    if not walk_in:
        return

    # Rebuild SYSTEM_DERIVED Walk-in lines from current counts.
    closing.sales_lines.filter(
        channel=walk_in, source=LineSource.SYSTEM_DERIVED
    ).delete()
    for count in counts:
        qty = count.derived_walkin_sold
        if qty <= 0:
            continue
        price, _basis = resolve_price(count.product, walk_in, closing.closing_date)
        line = DailyClosingSalesLine(
            daily_closing=closing,
            product=count.product,
            channel=walk_in,
            quantity_sold=qty,
            unit_price=price,
            source=LineSource.SYSTEM_DERIVED,
        )
        line.recompute()
        line.save()


def sync_cash_payment_entry(closing):
    """Set the primary-cash PaymentEntry to the CURRENT computed_cash right
    before it's posted to the ledger. Without this, posting would use whatever
    amount the cash PaymentEntry last held — stale if the sales lines changed
    since (e.g. staff never revisited the Payments step, or a sell-correction
    edited yesterday's sale after the day was already locked) — silently
    corrupting the account's running balance by the gap.

    Re-fetches `closing` fresh so `computed_cash` (which reads sales_lines) is
    never computed against a stale prefetch cache the caller might be holding."""
    from finance.models import FinancialAccount

    # Each outlet has its own primary till (see finance.services.
    # seed_default_accounts_for_outlet) — scoped by outlet, not just
    # organization, so one outlet's closing never posts into another's cash.
    outlet_id = closing.outlet_id
    primary_cash = (
        FinancialAccount.objects.filter(outlet_id=outlet_id, is_primary_cash=True).first()
        or FinancialAccount.objects.filter(outlet_id=outlet_id, account_type="CASH", is_active=True).first()
    )
    if not primary_cash:
        return
    closing_fresh = DailyClosing.objects.get(pk=closing.pk)
    cash_obj, _ = PaymentEntry.objects.get_or_create(
        daily_closing=closing_fresh, account=primary_cash
    )
    cash_obj.amount = closing_fresh.computed_cash
    cash_obj.save()


def record_account_transactions(closing, user):
    """Idempotently (re-)write SALES_COLLECTION transactions for this closing —
    voids whatever was posted before and re-posts fresh. Two kinds of legs:

    1. One per payment entry (cash/bKash/card) — from the current PaymentEntry
       amounts, as before.
    2. One per Direct-to-account channel that sold anything today, into that
       channel's holding account (SalesChannel.holding_account) — the net
       revenue the platform now owes the outlet, tracked there until it's
       actually settled (see mark_channel_settlement_received). A channel with
       no holding account configured is silently skipped — there's nowhere to
       post it, and generate/mark-received will surface that gap to the owner.

    Safe to call any number of times while the day is still being finalized
    (submit() re-running before the owner's lock(), or lock() itself
    re-syncing a flagged day) — at that point nothing has been reported as
    "settled" yet, so silently replacing these legs is just finishing a draft,
    not rewriting history.

    NOT used for post-lock corrections (see post_cash_correction below) — once
    a day is closed and time has passed, a later fix should never silently
    overwrite what was originally posted."""
    from finance import services as finance_services
    from finance.models import AccountTransaction, SourceType, TransactionType

    for t in AccountTransaction.objects.filter(
        source_type=SourceType.DAILY_CLOSING, source_id=closing.id,
    ):
        finance_services.void_transaction(t.id)
    for payment in closing.payments.select_related("account").filter(amount__gt=0):
        finance_services.post_transaction(
            account=payment.account, transaction_type=TransactionType.SALES_COLLECTION,
            amount=payment.amount, date=closing.closing_date, entered_by=user,
            source_type=SourceType.DAILY_CLOSING, source_id=closing.id,
            note=f"Day closing — {closing.closing_date}",
        )

    channel_totals = defaultdict(Decimal)
    for line in closing.sales_lines.select_related("channel").filter(
        channel__settlement_type=SettlementType.DIRECT_TO_ACCOUNT
    ):
        channel_totals[line.channel] += line.net_amount

    # Reported receivables (e.g. Foodpanda's imported "Estimated earnings")
    # override the computed net_amount estimate for their channel — real
    # per-order fee math beats our flat commission_rate approximation. A
    # channel with a reported receivable but no sales lines yet (e.g. every
    # order was unresolved/unmapped) still needs including here, not just
    # overriding an existing total.
    for receivable in closing.channel_receivables.select_related("channel").filter(
        channel__settlement_type=SettlementType.DIRECT_TO_ACCOUNT
    ):
        channel_totals[receivable.channel] = receivable.reported_amount

    for channel, amount in channel_totals.items():
        if amount <= 0:
            continue
        # Foodpanda/Pathao settle PER OUTLET — holding_account_for() resolves
        # this outlet's own ChannelHoldingAccount override, falling back to
        # the channel's plain holding_account only if one was never set up.
        holding_account = channel.holding_account_for(closing.outlet)
        if not holding_account:
            continue
        finance_services.post_transaction(
            account=holding_account, transaction_type=TransactionType.SALES_COLLECTION,
            amount=amount, date=closing.closing_date, entered_by=user,
            source_type=SourceType.DAILY_CLOSING, source_id=closing.id,
            note=f"{channel.name} online sales — {closing.closing_date}",
        )


def record_commission_expenses(closing, user):
    """Idempotently (re-)register an Expense for each Collected-at-outlet
    channel's commission on this closing (e.g. Foodi) — voids/removes
    whatever this closing registered before and re-creates fresh, same
    pattern as record_account_transactions.

    Staff physically collect the FULL gross amount for these channels (see
    DailyClosingSalesLine.recompute) — the commission owed to the platform
    never left the drawer on its own, so it's billed to the business as an
    expense instead of silently reducing the day's cash. Paid from the
    organization's primary cash account when one is configured; the Expense
    is still created (for the P&L/liability record) even without one, just
    with nothing posted to the ledger — same tolerance Expense already has
    for a missing paid_from_account elsewhere.

    Safe to call any number of times while the day is still being finalized,
    same caveats as record_account_transactions (not for post-lock
    corrections)."""
    from costs.models import CostCategory, Expense
    from finance import services as finance_services
    from finance.models import AccountTransaction, FinancialAccount, SourceType, TransactionType

    for expense in Expense.objects.filter(
        source_type=SourceType.DAILY_CLOSING, source_id=closing.id, is_deleted=False,
    ):
        for t in AccountTransaction.objects.filter(source_type=SourceType.EXPENSE, source_id=expense.id):
            finance_services.void_transaction(t.id)
        expense.delete()

    commission_totals = defaultdict(Decimal)
    for line in closing.sales_lines.select_related("channel").filter(
        channel__settlement_type=SettlementType.COLLECTED_AT_OUTLET
    ):
        commission_totals[line.channel] += line.commission_amount

    channels_with_commission = {c for c, amount in commission_totals.items() if amount > 0}
    if not channels_with_commission:
        return

    category = CostCategory.objects.filter(name="Sales Commission").first()
    cash_account = FinancialAccount.objects.filter(
        outlet_id=closing.outlet_id, is_primary_cash=True,
    ).first()

    for channel in channels_with_commission:
        amount = commission_totals[channel]
        expense = Expense.objects.create(
            outlet=closing.outlet, date=closing.closing_date, category=category,
            amount=amount, paid_from_account=cash_account, entered_by=user,
            description=f"{channel.name} commission — {closing.closing_date}",
            source_type=SourceType.DAILY_CLOSING, source_id=closing.id,
        )
        if cash_account:
            finance_services.post_transaction(
                account=cash_account, transaction_type=TransactionType.EXPENSE_PAYMENT,
                amount=-amount, date=closing.closing_date, entered_by=user,
                source_type=SourceType.EXPENSE, source_id=expense.id,
                note=expense.description,
            )


def post_cash_correction(closing, user, note=""):
    """Reconcile the primary-cash account after a POST-LOCK correction (e.g.
    reports.views.correct_sells fixing a wrong sale on an already-closed day)
    — without rewriting what was originally posted.

    Unlike record_account_transactions, this never voids the original
    SALES_COLLECTION entry. It posts one standalone ADJUSTMENT transaction for
    just the delta, dated TODAY (not the closing date — the cash wasn't
    actually adjusted in the drawer back then, it's a paper correction made
    now), so the ledger reads as real bookkeeping: "Feb 10 closing: ৳500" and
    "Feb 12: sell correction −৳100" as two distinct, dated entries that net to
    the same corrected balance — never a single silently-edited ৳400.

    Returns the AccountTransaction posted, or None if there was nothing to
    correct (delta == 0, or no primary-cash account configured)."""
    from django.utils import timezone
    from finance import services as finance_services
    from finance.models import FinancialAccount, SourceType, TransactionType

    outlet_id = closing.outlet_id
    primary_cash = (
        FinancialAccount.objects.filter(outlet_id=outlet_id, is_primary_cash=True).first()
        or FinancialAccount.objects.filter(outlet_id=outlet_id, account_type="CASH", is_active=True).first()
    )
    if not primary_cash:
        return None

    closing_fresh = DailyClosing.objects.get(pk=closing.pk)
    cash_obj, _ = PaymentEntry.objects.get_or_create(
        daily_closing=closing_fresh, account=primary_cash
    )
    old_amount = cash_obj.amount
    new_amount = closing_fresh.computed_cash
    delta = new_amount - old_amount

    cash_obj.amount = new_amount
    cash_obj.save()

    if delta == 0:
        return None
    return finance_services.post_transaction(
        account=primary_cash, transaction_type=TransactionType.ADJUSTMENT,
        amount=delta, date=timezone.localdate(), entered_by=user,
        source_type=SourceType.DAILY_CLOSING, source_id=closing.id,
        note=note or f"Sell correction for {closing.closing_date} closing",
    )


def compute_channel_settlement_expected(outlet, channel, period_start, period_end):
    """Σ net_amount of this channel's sales lines, for closings in
    [period_start, period_end] at this outlet, that have actually been
    finalized (SUBMITTED or LOCKED) — a still-open DRAFT day's lines can
    still change, so counting them would make "expected" drift under the
    owner's feet before the day is even done."""
    lines = DailyClosingSalesLine.objects.filter(
        channel=channel,
        daily_closing__outlet=outlet,
        daily_closing__closing_date__gte=period_start,
        daily_closing__closing_date__lte=period_end,
        daily_closing__status__in=[ClosingStatus.SUBMITTED, ClosingStatus.LOCKED],
    )
    return sum((l.net_amount for l in lines), Decimal("0"))


def generate_channel_settlement(outlet, channel, period_start, period_end):
    """Get-or-create the settlement period and (re-)stamp its expected_amount
    from actual sales lines. Safe to call again on the same period before it's
    received — e.g. to pull in a late-submitted day's lines — but once money
    has actually arrived (received_amount is set) the expected figure is left
    alone so it can't silently drift out from under a finished reconciliation."""
    if channel.settlement_type != SettlementType.DIRECT_TO_ACCOUNT:
        raise ValueError(f"{channel.name} is not a Direct-to-account channel.")

    settlement, _ = ChannelSettlement.objects.get_or_create(
        outlet=outlet, channel=channel, period_start=period_start, period_end=period_end,
    )
    if settlement.received_amount is None:
        settlement.expected_amount = compute_channel_settlement_expected(
            outlet, channel, period_start, period_end
        )
        settlement.save(update_fields=["expected_amount"])
    return settlement


def mark_channel_settlement_received(
    settlement, *, received_amount, received_date, deposit_account, user, notes=None, status=None
):
    """Record the actual payout as a TRANSFER out of the channel's holding
    account into wherever it really landed (`deposit_account` — a Bank/Mobile
    Wallet/Cash account picked by the owner), dated the day it actually
    arrived (not the sales period). The holding account already carries the
    full expected revenue (posted day-by-day at close, see
    record_account_transactions) — moving only `received_amount` out of it
    deliberately leaves any gap vs. expected_amount sitting in the holding
    balance, visible as money still owed rather than silently absorbed.

    Idempotent: re-calling (to correct a typo'd amount/date/account) voids
    whatever this settlement posted before and re-posts fresh, so the ledger
    never carries two legs for the same settlement."""
    from finance import services as finance_services
    from finance.models import AccountTransaction, SourceType

    channel = settlement.channel
    holding_account = channel.holding_account_for(settlement.outlet)
    if received_amount and not holding_account:
        raise ValueError(
            f"{channel.name} has no holding account configured for {settlement.outlet} — "
            "set one in Settings → Sales channels before recording a receipt."
        )
    if received_amount and not deposit_account:
        raise ValueError("deposit_account is required — pick where the payout actually landed.")

    for t in AccountTransaction.objects.filter(
        source_type=SourceType.CHANNEL_SETTLEMENT, source_id=settlement.id,
    ):
        finance_services.void_transaction(t.id)

    settlement.received_amount = received_amount
    settlement.received_date = received_date
    settlement.deposit_account = deposit_account if received_amount else None
    if notes is not None:
        settlement.notes = notes
    if status:
        settlement.status = status
    elif received_amount < settlement.expected_amount:
        settlement.status = SettlementStatus.PARTIAL
    else:
        settlement.status = SettlementStatus.RECEIVED
    settlement.save()

    if received_amount:
        finance_services.post_transfer_pair(
            from_account=holding_account, to_account=deposit_account,
            amount=received_amount, date=received_date, entered_by=user,
            source_type=SourceType.CHANNEL_SETTLEMENT, source_id=settlement.id,
            note_out=f"{channel.name} settlement {settlement.period_start}–{settlement.period_end}",
            note_in=f"{channel.name} payout received",
        )
    return settlement
