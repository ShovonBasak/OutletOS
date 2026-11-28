from rest_framework import serializers

from .models import (
    AccountType, FinancialAccount, AccountRoleAccess, RoleDefaultAccount,
    AccountTransaction, AccountTransfer, CapitalTransaction, AccountBalanceCheck,
)


class FinancialAccountSerializer(serializers.ModelSerializer):
    current_balance = serializers.ReadOnlyField()
    account_type_display = serializers.CharField(source="get_account_type_display", read_only=True)
    # None/"" means `outlet` is null — shared across every outlet in the
    # organization (see FinancialAccountViewSet.get_queryset for how that's
    # actually enforced, not just a display label).
    outlet_name = serializers.CharField(source="outlet.name", read_only=True, default=None)
    # Whether DELETE would currently succeed — mirrors
    # FinancialAccountViewSet.perform_destroy exactly, so the UI can hide/
    # disable the delete action instead of letting the owner hit a 400.
    # Deactivating (is_active=False) is always allowed regardless of this.
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = FinancialAccount
        fields = [
            "id", "outlet", "outlet_name", "account_type", "account_type_display", "name", "provider",
            "opening_balance", "opening_balance_date", "is_active", "is_primary_cash",
            "accepts_customer_payments", "is_protected", "can_delete", "current_balance",
        ]
        read_only_fields = ["is_protected"]

    def get_can_delete(self, obj):
        if obj.is_protected:
            return False
        has_history = (
            obj.transactions.exists()
            or obj.transfers_out.exists()
            or obj.transfers_in.exists()
            or obj.capital_transactions.exists()
            or obj.daily_payments.exists()
            or obj.channel_settlements_received.exists()
        )
        if has_history:
            return False
        return not obj.sales_channels.filter(is_active=True).exists()

    def validate(self, attrs):
        accepts = attrs.get(
            "accepts_customer_payments",
            self.instance.accepts_customer_payments if self.instance else False,
        )
        account_type = attrs.get(
            "account_type", self.instance.account_type if self.instance else None
        )
        if accepts and account_type not in (AccountType.BANK, AccountType.MOBILE_WALLET):
            raise serializers.ValidationError({
                "accepts_customer_payments": "Only Bank and Mobile Wallet accounts can accept customer payments.",
            })
        return attrs


class FinancialAccountNameSerializer(serializers.ModelSerializer):
    """Staff-safe: names and type only, no balances."""
    class Meta:
        model = FinancialAccount
        fields = ["id", "account_type", "name", "is_active", "is_primary_cash", "accepts_customer_payments"]


class AccountTransactionSerializer(serializers.ModelSerializer):
    entered_by_name = serializers.CharField(source="entered_by.name", read_only=True)
    account_name = serializers.CharField(source="account.name", read_only=True)
    transaction_type_display = serializers.CharField(source="get_transaction_type_display", read_only=True)
    counterpart_account_name = serializers.SerializerMethodField()

    # Fields locked once a transaction is posted — real accounting software
    # doesn't edit posted ledger entries in place (that would require
    # re-cascading every later balance); correct a mistake by deleting and
    # re-entering instead. Only `note` stays freely editable.
    LOCKED_FIELDS = ("account", "amount", "date", "transaction_type")

    class Meta:
        model = AccountTransaction
        fields = [
            "id", "account", "account_name", "transaction_type", "transaction_type_display",
            "amount", "date", "source_type", "source_id",
            "entered_by", "entered_by_name", "note", "counterpart_account_name",
            "balance_before", "balance_after", "created_at",
        ]
        read_only_fields = ["entered_by", "balance_before", "balance_after", "created_at"]

    def get_counterpart_account_name(self, obj):
        # A transfer posts two linked legs (same source_type/source_id, see
        # finance.services.post_transfer_pair) — one leg can't show "this
        # moved money" without naming the account on the other end.
        if obj.transaction_type not in ("TRANSFER_IN", "TRANSFER_OUT") or not obj.source_id:
            return None
        sibling = (
            AccountTransaction.objects
            .filter(source_type=obj.source_type, source_id=obj.source_id)
            .exclude(pk=obj.pk).exclude(account_id=obj.account_id)
            .select_related("account").first()
        )
        return sibling.account.name if sibling else None

    def update(self, instance, validated_data):
        changed = [
            f for f in self.LOCKED_FIELDS
            if f in validated_data and validated_data[f] != getattr(instance, f)
        ]
        if changed:
            raise serializers.ValidationError({
                f: "Locked after posting — delete and re-create instead of editing." for f in changed
            })
        return super().update(instance, validated_data)


class AccountTransferSerializer(serializers.ModelSerializer):
    from_account_name = serializers.CharField(source="from_account.name", read_only=True)
    to_account_name = serializers.CharField(source="to_account.name", read_only=True)
    entered_by_name = serializers.CharField(source="entered_by.name", read_only=True)

    class Meta:
        model = AccountTransfer
        fields = [
            "id", "from_account", "from_account_name", "to_account", "to_account_name",
            "amount", "date", "note", "entered_by", "entered_by_name",
        ]
        read_only_fields = ["entered_by"]


class CapitalTransactionSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source="account.name", read_only=True)
    entered_by_name = serializers.CharField(source="entered_by.name", read_only=True)
    direction_display = serializers.CharField(source="get_direction_display", read_only=True)

    class Meta:
        model = CapitalTransaction
        fields = [
            "id", "account", "account_name", "direction", "direction_display",
            "amount", "date", "note", "entered_by", "entered_by_name",
        ]
        read_only_fields = ["entered_by"]


class AccountBalanceCheckSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source="account.name", read_only=True)
    checked_by_name = serializers.CharField(source="checked_by.name", read_only=True)
    reason_display = serializers.CharField(source="get_reason_display", read_only=True)

    class Meta:
        model = AccountBalanceCheck
        fields = [
            "id", "account", "account_name", "checked_at", "checked_by",
            "checked_by_name", "system_balance", "actual_balance",
            "discrepancy", "reason", "reason_display", "note",
        ]
        read_only_fields = ["checked_by", "system_balance", "discrepancy"]


class AccountRoleAccessSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source="account.name", read_only=True)
    account_type = serializers.CharField(source="account.account_type", read_only=True)

    class Meta:
        model = AccountRoleAccess
        fields = ["id", "role", "account", "account_name", "account_type"]


class RoleDefaultAccountSerializer(serializers.ModelSerializer):
    account_name = serializers.CharField(source="account.name", read_only=True)
    account_type = serializers.CharField(source="account.account_type", read_only=True)

    class Meta:
        model = RoleDefaultAccount
        fields = ["id", "role", "account", "account_name", "account_type"]
        read_only_fields = ["id"]
