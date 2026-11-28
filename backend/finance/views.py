from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.mixins import OrganizationOwnedMixin, OrgScopedQuerySetMixin
from accounts.permissions import IsAdmin, IsOwner, IsOwnerFullAdminReadOnly
from accounts.scoping import resolve_organization_id, resolve_outlet_param
from . import services
from .models import (
    AccountType, FinancialAccount, AccountRoleAccess, RoleDefaultAccount,
    AccountTransaction, AccountTransfer, CapitalTransaction, AccountBalanceCheck,
)
from .serializers import (
    FinancialAccountSerializer, FinancialAccountNameSerializer,
    AccountRoleAccessSerializer, RoleDefaultAccountSerializer,
    AccountTransactionSerializer, AccountTransferSerializer,
    CapitalTransactionSerializer, AccountBalanceCheckSerializer,
)


class FinancialAccountViewSet(OrganizationOwnedMixin, viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_serializer_class(self):
        if self.request.user.is_owner_or_admin:
            return FinancialAccountSerializer
        return FinancialAccountNameSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsAuthenticated()]
        return [IsOwner()]

    def get_queryset(self):
        qs = self.scope_queryset(FinancialAccount.objects.all())
        # Detail actions (retrieve/update/destroy) must see all accounts so that
        # inactive accounts can be fetched and reactivated — only filter on list.
        if self.action != "list":
            return qs
        # Apply role-based account access if configured for this user's role —
        # scoped to the caller's own organization. AccountRoleAccess has no
        # organization field of its own (it points at an account, which does),
        # so an unscoped lookup here would pull in every OTHER org's role
        # restrictions too — those account ids never match this org's qs, so
        # the intersection silently comes back empty regardless of what this
        # org itself has configured.
        role = self.request.user.role
        role_ids = list(
            AccountRoleAccess.objects.filter(
                role=role, account__organization_id=self.request.user.organization_id
            ).values_list("account_id", flat=True)
        )
        if role_ids:
            qs = qs.filter(id__in=role_ids)
        # Outlet-aware visibility: an account with no outlet set is shared
        # across every outlet in the org (see FinancialAccount.outlet's
        # docstring-equivalent in the model and the owner-facing "Shared
        # across outlets" toggle on Manage Accounts); one with an outlet set
        # is visible only there. resolve_outlet_param falls back to the
        # caller's own outlet (STAFF) or the org's single outlet (OWNER of a
        # single-outlet org) when no ?outlet= is given, so this is a no-op
        # for every org that only has one outlet — i.e. every real tenant
        # today — and only takes effect once a multi-outlet org's caller
        # names/has an outlet.
        outlet_id = resolve_outlet_param(self.request)
        if outlet_id:
            qs = qs.filter(Q(outlet_id=outlet_id) | Q(outlet__isnull=True))
        if not self.request.user.is_owner_or_admin:
            return qs.filter(is_active=True)
        if self.request.query_params.get("is_active") != "all":
            return qs.filter(is_active=True)
        return qs

    def partial_update(self, request, *args, **kwargs):
        # Enforce single primary-cash account PER OUTLET (not per
        # organization — each outlet has its own till; see
        # finance.services.seed_default_accounts_for_outlet). An account
        # with outlet=None (a genuinely shared account marked primary —
        # not how the 3 core accounts are created anymore, but still
        # possible for older data) is scoped against other shared accounts
        # only, via the same filter: outlet=None matches outlet=None.
        if request.data.get("is_primary_cash"):
            account = self.get_object()
            FinancialAccount.objects.filter(
                organization=account.organization, outlet=account.outlet,
            ).exclude(pk=account.pk).update(is_primary_cash=False)
        return super().partial_update(request, *args, **kwargs)

    def perform_update(self, serializer):
        old = self.get_object()
        old_ob, old_obd = old.opening_balance, old.opening_balance_date
        account = serializer.save()
        if account.opening_balance != old_ob or account.opening_balance_date != old_obd:
            # Every existing transaction's balance_before/after was computed
            # against the OLD opening_balance — the whole chain needs redoing.
            services.rebuild_account_balances(account.id)

    def perform_destroy(self, instance):
        """Deletion (distinct from deactivation, which is a plain PATCH
        is_active=False and always allowed) is blocked for:
        - is_protected accounts (Owner Cash, Shop Cash, CP Supplier Credit —
          every org's daily operations/COGS accounting depends on these
          existing, by name, somewhere in the org).
        - any account with real ledger history — hard-deleting it would
          cascade-delete that history (AccountTransaction.account is
          on_delete=CASCADE), silently erasing P&L-relevant records.
        - an account currently in use as an active SalesChannel's
          holding_account (e.g. "Foodpanda Holding" while Foodpanda is
          live and Direct-to-account) — necessary only for as long as that
          channel actually uses it, so this is checked dynamically rather
          than via a permanent flag; switch or deactivate the channel first.
        """
        if instance.is_protected:
            raise ValidationError(
                "This is a core account your organization always needs — deactivate it instead of deleting."
            )
        has_history = (
            instance.transactions.exists()
            or instance.transfers_out.exists()
            or instance.transfers_in.exists()
            or instance.capital_transactions.exists()
            or instance.daily_payments.exists()
            or instance.channel_settlements_received.exists()
        )
        if has_history:
            raise ValidationError(
                "This account has transaction or payment history — deactivate it instead of deleting."
            )
        active_channel = instance.sales_channels.filter(is_active=True).first()
        if active_channel:
            raise ValidationError(
                f'This account is the holding account for the active "{active_channel.name}" sales '
                "channel — switch or deactivate that channel first."
            )
        instance.delete()

    @action(detail=False, methods=["get"], permission_classes=[IsOwnerFullAdminReadOnly])
    def summary(self, request):
        """All active accounts with current balances — owner dashboard."""
        accounts = self.scope_queryset(FinancialAccount.objects.filter(is_active=True))
        data = FinancialAccountSerializer(accounts, many=True).data
        return Response(data)

    @action(detail=True, methods=["post"], permission_classes=[IsOwner], url_path="recompute-balances")
    def recompute_balances(self, request, pk=None):
        """Owner self-service repair — full replay from opening_balance.
        Idempotent; safe to run any time. Returns how many rows actually changed."""
        result = services.rebuild_account_balances(pk)
        return Response(result)

    @action(detail=False, methods=["post"], permission_classes=[IsOwner], url_path="create-defaults")
    def create_defaults(self, request):
        """Onboarding wizard step: seed THIS OUTLET's own default accounts —
        "Owner Cash", "Shop Cash" (primary), "CP Supplier Credit", and a
        holding account per active Direct-to-account sales channel. Body:
        {outlet}. In practice this now almost always finds everything
        already created — OutletViewSet.perform_create calls the same
        service function the moment the outlet itself is created (see
        finance.services.seed_default_accounts_for_outlet for why none of
        these are shared across outlets) — this action mainly exists as the
        wizard's explicit step/re-trigger and stays idempotent regardless."""
        outlet_id = request.data.get("outlet")
        if not outlet_id:
            raise ValidationError({"outlet": "This field is required."})

        org = self.resolve_organization()
        if org is None:
            raise ValidationError("Could not resolve your organization.")

        from catalog.models import Outlet
        outlet = Outlet.objects.filter(pk=outlet_id, organization=org).first()
        if outlet is None:
            raise ValidationError({"outlet": "Outlet not found in your organization."})

        with transaction.atomic():
            created = services.seed_default_accounts_for_outlet(outlet)

        return Response(FinancialAccountSerializer(created, many=True).data, status=201)


class AccountTransactionPagination(PageNumberPagination):
    # 100 default keeps today's callers (the full transaction log, which
    # fetches one page and has no pager UI) unchanged; the Accounts
    # dashboard's "Recent activity" explicitly asks for page_size=10.
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 200


class AccountTransactionViewSet(OrgScopedQuerySetMixin, viewsets.ModelViewSet):
    """
    Read/write for owner; admin reads for support. destroy is the one
    exception — kept admin-only as an audit safety net, independent of the
    tenant's own owner.
    Expense/transfer/capital actions auto-create their transactions elsewhere.
    """
    queryset = AccountTransaction.objects.select_related("account", "entered_by")
    serializer_class = AccountTransactionSerializer
    pagination_class = AccountTransactionPagination
    org_lookup = "account__organization"

    def get_permissions(self):
        if self.action == "destroy":
            return [IsAdmin()]
        return [IsOwnerFullAdminReadOnly()]

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("account"):
            qs = qs.filter(account_id=p["account"])
        if p.get("date_from"):
            qs = qs.filter(date__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(date__lte=p["date_to"])
        if p.get("transaction_type"):
            qs = qs.filter(transaction_type=p["transaction_type"])
        # Same convention as FinancialAccountViewSet: an explicit ?outlet=
        # narrows to activity on accounts relevant to that outlet (its own
        # + every shared account), for the outlet-scoped "Recent activity" /
        # transactions ledger. No-op when omitted — the account-level filter
        # above already disambiguates when a caller wants one specific
        # account's full history regardless of outlet.
        outlet_id = resolve_outlet_param(self.request)
        if outlet_id:
            qs = qs.filter(Q(account__outlet_id=outlet_id) | Q(account__outlet__isnull=True))
        return qs

    def perform_create(self, serializer):
        v = serializer.validated_data
        txn = services.post_transaction(
            account=v["account"], transaction_type=v["transaction_type"], amount=v["amount"],
            date=v["date"], entered_by=self.request.user, source_type="MANUAL",
            source_id=v.get("source_id"), note=v.get("note", ""),
        )
        serializer.instance = txn

    def perform_destroy(self, instance):
        services.void_transaction(instance.id)


class AccountTransferViewSet(OrgScopedQuerySetMixin, viewsets.ModelViewSet):
    queryset = AccountTransfer.objects.select_related("from_account", "to_account", "entered_by")
    serializer_class = AccountTransferSerializer
    permission_classes = [IsOwnerFullAdminReadOnly]
    org_lookup = "from_account__organization"

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("date_from"):
            qs = qs.filter(date__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(date__lte=p["date_to"])
        return qs

    def perform_create(self, serializer):
        transfer = serializer.save(entered_by=self.request.user)
        services.post_transfer_pair(
            from_account=transfer.from_account, to_account=transfer.to_account,
            amount=transfer.amount, date=transfer.date, entered_by=self.request.user,
            source_type="ACCOUNT_TRANSFER", source_id=transfer.id,
            note_out=transfer.note or f"Transfer to {transfer.to_account.name}",
            note_in=transfer.note or f"Transfer from {transfer.from_account.name}",
        )

    def perform_destroy(self, instance):
        for t in AccountTransaction.objects.filter(
            source_type="ACCOUNT_TRANSFER", source_id=instance.id
        ):
            services.void_transaction(t.id)
        instance.delete()


class CapitalTransactionViewSet(OrgScopedQuerySetMixin, viewsets.ModelViewSet):
    queryset = CapitalTransaction.objects.select_related("account", "entered_by")
    serializer_class = CapitalTransactionSerializer
    permission_classes = [IsOwnerFullAdminReadOnly]
    org_lookup = "account__organization"

    def get_queryset(self):
        qs = super().get_queryset()
        p = self.request.query_params
        if p.get("date_from"):
            qs = qs.filter(date__gte=p["date_from"])
        if p.get("date_to"):
            qs = qs.filter(date__lte=p["date_to"])
        return qs

    def perform_create(self, serializer):
        cap = serializer.save(entered_by=self.request.user)
        signed_amount = cap.amount if cap.direction == "INJECTION" else -cap.amount
        txn_type = "CAPITAL_INJECTION" if cap.direction == "INJECTION" else "OWNER_WITHDRAWAL"
        services.post_transaction(
            account=cap.account, transaction_type=txn_type, amount=signed_amount, date=cap.date,
            entered_by=self.request.user, source_type="CAPITAL_TRANSACTION", source_id=cap.id,
            note=cap.note or cap.get_direction_display(),
        )

    def perform_destroy(self, instance):
        for t in AccountTransaction.objects.filter(
            source_type="CAPITAL_TRANSACTION", source_id=instance.id
        ):
            services.void_transaction(t.id)
        instance.delete()


class AccountBalanceCheckViewSet(OrgScopedQuerySetMixin, viewsets.ModelViewSet):
    queryset = AccountBalanceCheck.objects.select_related("account", "checked_by")
    serializer_class = AccountBalanceCheckSerializer
    permission_classes = [IsOwnerFullAdminReadOnly]
    org_lookup = "account__organization"

    def perform_create(self, serializer):
        from django.db import transaction as db_transaction

        account = serializer.validated_data["account"]
        actual_balance = serializer.validated_data["actual_balance"]

        # Lock before reading current_balance — otherwise a concurrent posting
        # between this read and the eventual ADJUSTMENT write could make the
        # computed discrepancy wrong (a classic read-then-write race).
        with db_transaction.atomic():
            locked = FinancialAccount.objects.select_for_update().get(pk=account.pk)
            system_balance = locked.current_balance
            discrepancy = actual_balance - system_balance

            check = serializer.save(
                checked_by=self.request.user,
                system_balance=system_balance,
                discrepancy=discrepancy,
            )

            if discrepancy != 0:
                services.post_transaction(
                    account=locked, transaction_type="ADJUSTMENT", amount=discrepancy,
                    date=check.checked_at.date(), entered_by=self.request.user,
                    source_type="ACCOUNT_BALANCE_CHECK", source_id=check.id,
                    note=f"Balance reconciliation: {check.get_reason_display() or 'Adjustment'}",
                )


class StaffCashView(APIView):
    """
    GET  — returns the primary cash account balance + all other active accounts.
    POST — creates a transfer from primary cash to another account.
    Accessible to any authenticated user (staff or owner).
    """
    permission_classes = [IsAuthenticated]

    def _cash_account(self, request):
        # Each outlet has its own primary till (see finance.services.
        # seed_default_accounts_for_outlet) — scoped by outlet, not just
        # organization, so staff at Outlet B never resolve Outlet A's cash.
        outlet_id = resolve_outlet_param(request)
        return FinancialAccount.objects.filter(
            outlet_id=outlet_id, is_primary_cash=True, is_active=True
        ).first()

    def get(self, request):
        cash = self._cash_account(request)
        if not cash:
            return Response({"error": "No primary cash account configured."}, status=404)

        outlet_id = resolve_outlet_param(request)
        others = (
            FinancialAccount.objects
            .filter(
                Q(outlet_id=outlet_id) | Q(outlet__isnull=True),
                organization_id=resolve_organization_id(request), is_active=True,
            )
            .exclude(pk=cash.pk)
            .values("id", "name", "account_type")
        )
        return Response({
            "cash": {
                "id": cash.id,
                "name": cash.name,
                "balance": str(cash.current_balance),
            },
            "accounts": list(others),
        })

    def post(self, request):
        from django.db import transaction as db_transaction

        cash = self._cash_account(request)
        if not cash:
            return Response({"error": "No primary cash account configured."}, status=404)

        to_id = request.data.get("to_account")
        amount_raw = request.data.get("amount", "")
        note = request.data.get("note", "").strip()

        try:
            amount = Decimal(str(amount_raw))
        except (InvalidOperation, ValueError):
            return Response({"error": "Invalid amount."}, status=400)

        if amount <= 0:
            return Response({"error": "Amount must be greater than zero."}, status=400)

        outlet_id = resolve_outlet_param(request)
        try:
            to_account = FinancialAccount.objects.get(
                Q(outlet_id=outlet_id) | Q(outlet__isnull=True),
                pk=to_id, organization_id=resolve_organization_id(request), is_active=True,
            )
        except FinancialAccount.DoesNotExist:
            return Response({"error": "Destination account not found."}, status=400)

        if to_account.pk == cash.pk:
            return Response({"error": "Cannot transfer to the same account."}, status=400)

        from django.utils.timezone import now
        transfer_date = now().date()
        transfer_note = note or f"Transfer to {to_account.name}"

        # Lock cash before checking the balance — otherwise two concurrent
        # transfers can both pass this check before either commits (TOCTOU).
        with db_transaction.atomic():
            locked_cash = FinancialAccount.objects.select_for_update().get(pk=cash.pk)
            if amount > locked_cash.current_balance:
                return Response({"error": "Transfer amount exceeds available cash balance."}, status=400)

            transfer = AccountTransfer.objects.create(
                from_account=locked_cash, to_account=to_account, amount=amount,
                date=transfer_date, note=transfer_note, entered_by=request.user,
            )
            services.post_transfer_pair(
                from_account=locked_cash, to_account=to_account, amount=amount, date=transfer_date,
                entered_by=request.user, source_type="ACCOUNT_TRANSFER", source_id=transfer.id,
                note_out=transfer_note, note_in=f"Transfer from {cash.name}",
            )

        return Response({
            "detail": "Transfer recorded.",
            "new_cash_balance": str(locked_cash.current_balance),
        })


class StaffCashHistoryView(APIView):
    """Paginated cash-account transaction history — accessible to staff and owner."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        from django.core.paginator import Paginator
        from .models import TransactionType

        outlet_id = resolve_outlet_param(request)
        cash = FinancialAccount.objects.filter(
            outlet_id=outlet_id, is_primary_cash=True, is_active=True
        ).first()
        if not cash:
            return Response({"error": "No primary cash account configured."}, status=404)

        try:
            page = max(int(request.query_params.get("page", 1)), 1)
            page_size = min(int(request.query_params.get("page_size", 20)), 50)
        except (ValueError, TypeError):
            page, page_size = 1, 20

        qs = AccountTransaction.objects.filter(account=cash).order_by("-date", "-id")
        paginator = Paginator(qs, page_size)
        page_obj = paginator.get_page(page)

        from costs.models import Expense
        expense_ids = [
            t.source_id for t in page_obj.object_list
            if t.source_type == "EXPENSE" and t.source_id
        ]
        expense_cats: dict[int, str] = {}
        if expense_ids:
            for exp in Expense.objects.filter(id__in=expense_ids).select_related("category"):
                expense_cats[exp.id] = exp.category.name

        transfer_ids = [
            t.source_id for t in page_obj.object_list
            if t.transaction_type == "TRANSFER_OUT" and t.source_type == "ACCOUNT_TRANSFER" and t.source_id
        ]
        transfer_destinations: dict[int, str] = {}
        if transfer_ids:
            for tr in AccountTransfer.objects.filter(id__in=transfer_ids).select_related("to_account"):
                transfer_destinations[tr.id] = tr.to_account.name

        type_display = dict(TransactionType.choices)
        results = [
            {
                "id": t.id,
                "transaction_type": t.transaction_type,
                "transaction_type_display": type_display.get(t.transaction_type, t.transaction_type),
                "amount": str(t.amount),
                "date": str(t.date),
                "balance_before": str(t.balance_before),
                "balance_after": str(t.balance_after),
                "source_type": t.source_type,
                "note": t.note,
                "category_name": expense_cats.get(t.source_id) if t.source_type == "EXPENSE" else None,
                "transfer_to_account": transfer_destinations.get(t.source_id) if t.transaction_type == "TRANSFER_OUT" else None,
            }
            for t in page_obj.object_list
        ]

        others = list(
            FinancialAccount.objects
            .filter(
                Q(outlet_id=outlet_id) | Q(outlet__isnull=True),
                organization_id=resolve_organization_id(request), is_active=True,
            )
            .exclude(pk=cash.pk)
            .values("id", "name", "account_type")
        )

        return Response({
            "cash": {
                "id": cash.id,
                "name": cash.name,
                "balance": str(cash.current_balance),
            },
            "transactions": {
                "count": paginator.count,
                "page": page,
                "page_size": page_size,
                "total_pages": paginator.num_pages,
                "results": results,
            },
            "accounts": others,
        })


class AccountRoleAccessViewSet(OrgScopedQuerySetMixin, viewsets.ModelViewSet):
    """Owner-configurable: which accounts each role can see.

    GET    /account-role-access/        — list mappings for the caller's own org
    POST   /account-role-access/        — add a mapping {role, account}
    DELETE /account-role-access/{id}/   — remove a mapping
    """
    serializer_class = AccountRoleAccessSerializer
    permission_classes = [IsOwnerFullAdminReadOnly]
    queryset = AccountRoleAccess.objects.select_related("account").all()
    org_lookup = "account__organization"

    def get_queryset(self):
        qs = super().get_queryset()
        role = self.request.query_params.get("role")
        if role:
            qs = qs.filter(role=role)
        return qs


class RoleDefaultAccountViewSet(OrganizationOwnedMixin, viewsets.ModelViewSet):
    """Owner-configurable: which single account is the default for a role on
    expense/income/transfer-style screens (e.g. Owner Cash for owners, Shop
    Cash for staff). Independent of AccountRoleAccess — see RoleDefaultAccount's
    docstring for why this is a separate model rather than a flag on that one.

    GET    /role-default-accounts/        — list defaults for the caller's own org
    POST   /role-default-accounts/        — set a default {role, account}
                                             (upserts — one row per role per org)
    DELETE /role-default-accounts/{id}/   — clear a default
    """
    serializer_class = RoleDefaultAccountSerializer
    permission_classes = [IsOwnerFullAdminReadOnly]
    queryset = RoleDefaultAccount.objects.select_related("account").all()
    org_lookup = "organization"

    def get_queryset(self):
        qs = super().get_queryset()
        role = self.request.query_params.get("role")
        if role:
            qs = qs.filter(role=role)
        return qs

    def create(self, request, *args, **kwargs):
        org = self.resolve_organization()
        if org is None:
            raise ValidationError("Could not resolve your organization.")
        role = request.data.get("role")
        account_id = request.data.get("account")
        if not role or not account_id:
            raise ValidationError({"role": "This field is required.", "account": "This field is required."})
        obj, _ = RoleDefaultAccount.objects.update_or_create(
            organization=org, role=role, defaults={"account_id": account_id},
        )
        return Response(self.get_serializer(obj).data, status=201)
