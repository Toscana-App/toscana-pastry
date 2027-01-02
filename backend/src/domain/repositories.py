from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional, Sequence, Tuple

from domain.bank_account import StoredTransferAccount, TransferAccount
from domain.budgets import Budget
from domain.customer_address import CustomerAddress
from domain.dashboard import (
    DashboardPeriod,
    Granularity,
    PaymentSplit,
    SalesPoint,
    SalesTotals,
    StatusCount,
    TopProduct,
)
from domain.delivery import DeliveryLink
from domain.imports import ImportRow, ImportSession
from domain.models import (
    BusinessSettings,
    Ingredient,
    Product,
    StockMovement,
    StockStatus,
    Tenant,
    User,
    UserRole,
)
from domain.order import Order as PortalOrder
from domain.order_notifications import ClaimedNotification, NotificationRecipient
from domain.orders import Customer, Order, WeeklyProductTotal
from domain.storefront import StoredStorefrontSettings, StorefrontSettings


class UserRepository(ABC):
    @abstractmethod
    async def get_by_email(self, email: str) -> Optional[User]:
        pass

    @abstractmethod
    async def get_by_google_id(self, google_id: str) -> Optional[User]:
        pass

    @abstractmethod
    async def get_by_id(self, user_id: str) -> Optional[User]:
        pass

    @abstractmethod
    async def save(self, user: User) -> User:
        pass

    @abstractmethod
    async def set_password_hash(self, user_id: str, password_hash: str) -> None:
        """Guarda el hash de contraseña (registro, rehash, reset)."""
        pass

    @abstractmethod
    async def set_order_status_emails(self, user_id: str, enabled: bool) -> bool:
        """US-MAIL-01: the order emails switch; False when the user is gone."""

    @abstractmethod
    async def update_profile(
        self, user_id: str, values: dict[str, object]
    ) -> Optional[User]:
        """Write only these profile fields; None when the user is gone."""

    @abstractmethod
    async def get_all_by_role(self, role: UserRole) -> List[User]:
        pass

    @abstractmethod
    async def get_all(self) -> List[User]:
        pass


@dataclass(frozen=True)
class RefreshTokenRecord:
    jti: str
    user_id: str
    family_id: str
    expires_at: datetime
    revoked_at: Optional[datetime]
    successor_jti: Optional[str]


class RefreshTokenRepository(ABC):
    @abstractmethod
    async def add(
        self, jti: str, user_id: str, family_id: str, expires_at: datetime
    ) -> None:
        pass

    @abstractmethod
    async def get(self, jti: str) -> Optional[RefreshTokenRecord]:
        pass

    @abstractmethod
    async def rotate(
        self,
        predecessor_jti: str,
        successor_jti: str,
        user_id: str,
        family_id: str,
        expires_at: datetime,
        now: datetime,
    ) -> bool:
        pass

    @abstractmethod
    async def record_successor(self, predecessor_jti: str, successor_jti: str) -> None:
        pass

    @abstractmethod
    async def live_record(
        self, family_id: str, now: datetime
    ) -> Optional["RefreshTokenRecord"]:
        pass

    @abstractmethod
    async def revoke_family(self, family_id: str, now: datetime) -> None:
        pass

    @abstractmethod
    async def revoke_all_for_user(self, user_id: str) -> None:
        """Invalida todas las sesiones activas del usuario (cambio de contraseña)."""
        pass


class PasswordResetTokenRepository(ABC):
    """Tokens de recuperación: solo se persiste su SHA-256 (RF-P1-16/17)."""

    @abstractmethod
    async def create(self, user_id: str, token_hash: str, expires_at: datetime) -> None:
        pass

    @abstractmethod
    async def consume(self, token_hash: str) -> Optional[str]:
        """Usa el token (de un solo uso) y devuelve el user_id; None si inválido/expirado."""
        pass

    @abstractmethod
    async def revoke_others(
        self,
        user_id: str,
        *,
        except_token_hash: str | None = None,
        created_before: datetime | None = None,
    ) -> None:
        """Invalida los tokens pendientes del usuario, salvo el exceptuado y
        los creados en `created_before` o después (corte decidido por el
        use case: un envío lento no revoca un link más nuevo)."""
        pass

    @abstractmethod
    async def user_id_for_token(self, token_hash: str) -> Optional[str]:
        """Pre-lee el user_id SIN consumir el token (RF-P1-19: no quemar el
        link por una contraseña débil). None si inválido, expirado o gastado."""
        pass


class GoogleNonceRepository(ABC):
    @abstractmethod
    async def issue(self, nonce: str, ttl_seconds: int) -> str:
        pass

    @abstractmethod
    async def consume(self, nonce_id: str) -> Optional[str]:
        pass


class SettingsRepository(ABC):
    @abstractmethod
    async def get(self) -> Optional[BusinessSettings]:
        pass

    @abstractmethod
    async def save(self, settings: BusinessSettings) -> BusinessSettings:
        pass


class TransferAccountRepository(ABC):
    """Port of the transfer account (US-TRA-01)."""

    @abstractmethod
    async def get(self) -> Optional[StoredTransferAccount]:
        pass

    @abstractmethod
    async def save(
        self,
        account: TransferAccount,
        *,
        user_id: str,
        user_email: str,
        now: datetime,
        expected_version: int | None = None,
    ) -> StoredTransferAccount:
        """Store the account and log each changed field in the same commit.

        Saving the same values writes nothing. With ``expected_version``, raise
        TransferAccountConflictError when the stored version is another one.
        """


class StorefrontSettingsRepository(ABC):
    """Port of the storefront settings (US-ENT-01)."""

    @abstractmethod
    async def get(self) -> Optional[StoredStorefrontSettings]:
        pass

    @abstractmethod
    async def save(
        self, settings: StorefrontSettings, *, user_id: str, now: datetime
    ) -> StoredStorefrontSettings:
        pass


class TenantRepository(ABC):
    @abstractmethod
    async def get_by_user_id(self, user_id: str) -> Tenant | None:
        pass

    @abstractmethod
    async def save(self, tenant: Tenant) -> Tenant:
        pass


class IngredientRepository(ABC):
    @abstractmethod
    async def list(
        self,
        q: Optional[str],
        status: Optional[StockStatus],
        page: int,
        page_size: int,
    ) -> tuple[List[Ingredient], int]:
        pass

    @abstractmethod
    async def get(self, ingredient_id: str) -> Optional[Ingredient]:
        pass

    async def get_for_update(self, ingredient_id: str) -> Optional[Ingredient]:
        """Like ``get``, but holds the row until the transaction ends.

        A stock adjustment reads with it, so a concurrent writer (an order
        or another adjustment) can't change the stock between the read and
        ``add_movement``.
        """
        return await self.get(ingredient_id)

    @abstractmethod
    async def get_many(self, ingredient_ids: Sequence[str]) -> List[Ingredient]:
        pass

    @abstractmethod
    async def create(
        self,
        ingredient: Ingredient,
        initial_movement: Optional[StockMovement] = None,
    ) -> Ingredient:
        pass

    @abstractmethod
    async def update(self, ingredient: Ingredient) -> Optional[Ingredient]:
        pass

    @abstractmethod
    async def soft_delete(self, ingredient_id: str) -> Optional[Ingredient]:
        """Soft-delete the ingredient in one transaction, only if unused.

        Returns None when it doesn't exist or is already deleted. Raises
        IngredientInUseError when an active product recipe uses it.
        """

    @abstractmethod
    async def count_active_recipes(self, ingredient_id: str) -> int:
        pass

    @abstractmethod
    async def add_movement(
        self,
        ingredient_id: str,
        movement: StockMovement,
        new_stock_qty: Decimal,
    ) -> Optional[StockMovement]:
        pass

    @abstractmethod
    async def list_movements(
        self, ingredient_id: str, page: int, page_size: int
    ) -> tuple[List[StockMovement], int]:
        pass


class CustomerAddressRepository(ABC):
    @abstractmethod
    async def lock_book(self, user_id: str) -> None:
        pass

    @abstractmethod
    async def list_by_user(self, user_id: str) -> List[CustomerAddress]:
        pass

    @abstractmethod
    async def get_for_user(
        self, address_id: str, user_id: str
    ) -> Optional[CustomerAddress]:
        pass

    @abstractmethod
    async def insert(self, address: CustomerAddress, user_id: str) -> None:
        pass

    @abstractmethod
    async def set_fields(self, address: CustomerAddress, user_id: str) -> None:
        pass

    @abstractmethod
    async def set_default_flag(
        self, address_id: str, user_id: str, is_default: bool
    ) -> None:
        pass

    @abstractmethod
    async def remove(self, address_id: str, user_id: str) -> Optional[CustomerAddress]:
        pass

    @abstractmethod
    async def commit(self) -> None:
        pass


class ProductRepository(ABC):
    @abstractmethod
    async def list(
        self,
        q: Optional[str],
        category: Optional[str],
        page: int,
        page_size: int,
        tags: Optional[List[str]] = None,
    ) -> tuple[List[Product], int]:
        pass

    @abstractmethod
    async def tag_counts(self, published_only: bool = False) -> List[Tuple[str, int]]:
        """Count products per tag; ``published_only`` skips unavailable ones."""

    @abstractmethod
    async def category_counts(
        self, published_only: bool = False
    ) -> List[Tuple[str, int]]:
        """Count products per category; ``published_only`` skips unavailable ones."""

    @abstractmethod
    async def get(self, product_id: str) -> Optional[Product]:
        pass

    @abstractmethod
    async def create(self, product: Product) -> Product:
        pass

    @abstractmethod
    async def update(self, product: Product) -> Optional[Product]:
        pass

    @abstractmethod
    async def soft_delete(self, product_id: str) -> Optional[Product]:
        pass

    @abstractmethod
    async def count_orders(self, product_id: str) -> int:
        pass

    @abstractmethod
    async def distinct_categories(self) -> List[str]:
        pass

    @abstractmethod
    async def variant_names(self) -> List[str]:
        """Live variant names of live products, once each ignoring case."""


class CustomerRepository(ABC):
    @abstractmethod
    async def list(
        self,
        q: Optional[str],
        page: int,
        page_size: int,
    ) -> tuple[List["Customer"], int]:
        pass

    @abstractmethod
    async def get(self, customer_id: str) -> Optional["Customer"]:
        pass

    @abstractmethod
    async def update_address(
        self, customer_id: str, delivery_address: Optional[str]
    ) -> Optional["Customer"]:
        pass

    @abstractmethod
    async def get_or_create(self, customer: "Customer") -> tuple["Customer", bool]:
        pass


class OrderRepository(ABC):
    @abstractmethod
    async def list_orders(
        self,
        status: Optional[str],
        customer_id: Optional[str],
        q: Optional[str],
        date_from: Optional[date],
        date_to: Optional[date],
        page: int,
        page_size: int,
        paid: Optional[bool] = None,
    ) -> tuple[List["Order"], int]:
        pass

    @abstractmethod
    async def get_full(self, order_id: str) -> Optional["Order"]:
        pass

    @abstractmethod
    async def create_full(self, order: "Order") -> "Order":
        pass

    @abstractmethod
    async def create_full_from_budget(self, order: "Order", budget_id: str) -> "Order":
        """Insert the order and link it to the budget in one transaction.

        Raises BudgetAlreadyConvertedError, with nothing persisted, when the
        budget already points to an order (e.g. a concurrent conversion won).
        """

    @abstractmethod
    async def update_full(self, order: "Order") -> Optional["Order"]:
        pass

    @abstractmethod
    async def mark_whatsapp_sent(self, order: "Order", sent_at: datetime) -> None:
        pass

    @abstractmethod
    async def weekly_product_totals(
        self, date_from: date, date_to: date, statuses: Sequence[str]
    ) -> List["WeeklyProductTotal"]:
        """Units per product + flavor of the orders in range with those statuses."""


class BudgetRepository(ABC):
    @abstractmethod
    async def list(
        self,
        status: Optional[str],
        q: Optional[str],
        date_from: Optional[date],
        date_to: Optional[date],
        page: int,
        page_size: int,
    ) -> tuple[List["Budget"], int]:
        pass

    @abstractmethod
    async def get(self, budget_id: str) -> Optional["Budget"]:
        pass

    @abstractmethod
    async def create(self, budget: "Budget") -> "Budget":
        pass

    @abstractmethod
    async def update(self, budget: "Budget") -> Optional["Budget"]:
        pass

    @abstractmethod
    async def delete(self, budget_id: str) -> bool:
        pass

    @abstractmethod
    async def mark_converted(self, budget_id: str, order_id: str) -> bool:
        pass

    @abstractmethod
    async def mark_sent(self, budget: "Budget") -> "Budget":
        pass


class OrderTransitionStore(ABC):
    @abstractmethod
    async def enqueue_notification(
        self, order_id: str, event: str, *, at: datetime
    ) -> None:
        """US-MAIL-01: queue the status mail in the same transaction; a
        repeat of the same (order, event) is ignored."""

    @abstractmethod
    async def lock_order(self, order_id: str) -> Optional["Order"]:
        pass

    @abstractmethod
    async def lock_ingredients(
        self, ingredient_ids: List[str]
    ) -> Dict[str, Ingredient]:
        pass

    @abstractmethod
    async def apply_movements(
        self, changes: List[Tuple[Ingredient, StockMovement]]
    ) -> None:
        pass

    @abstractmethod
    async def set_status(self, order_id: str, status: str) -> None:
        pass

    @abstractmethod
    async def mark_cancelled(
        self,
        order_id: str,
        *,
        by: str,
        previous_status: str,
        reason: Optional[str],
        note: Optional[str],
        actor_id: Optional[str],
        at: datetime,
    ) -> None:
        """US-CAN-01: who cancelled, the coupon use back and an order event."""

    @abstractmethod
    async def commit(self) -> None:
        pass

    @abstractmethod
    async def rollback(self) -> None:
        pass

    @abstractmethod
    async def record_whatsapp_sent_within_limit(
        self, budget_id: str, masked_phone: str, since: datetime, limit: int
    ) -> Optional[datetime]:
        pass


class OrderCancellationStore(ABC):
    """US-CAN-01: writes of a cancellation or its request, in one commit.

    The use case decides; the store persists under the lock it took.
    """

    @abstractmethod
    async def enqueue_notification(
        self, order_id: str, event: str, *, at: datetime
    ) -> None:
        """US-MAIL-01: queue the status mail in the same transaction; a
        repeat of the same (order, event) is ignored."""

    @abstractmethod
    async def lock_order(self, order_id: str) -> Optional[PortalOrder]:
        pass

    @abstractmethod
    async def mark_cancelled(
        self,
        order_id: str,
        *,
        by: str,
        previous_status: str,
        reason: Optional[str],
        note: Optional[str],
        actor_id: Optional[str],
        at: datetime,
    ) -> None:
        """Status cancelled, who and why, coupon use back and an order event."""

    @abstractmethod
    async def mark_cancel_requested(
        self,
        order_id: str,
        *,
        reason: Optional[str],
        note: Optional[str],
        actor_id: str,
        at: datetime,
    ) -> None:
        pass

    @abstractmethod
    async def clear_cancel_request(
        self, order_id: str, *, actor_id: str, at: datetime
    ) -> bool:
        """Drop a pending request of a `new` order; False if there was none."""

    @abstractmethod
    async def commit(self) -> None:
        pass

    @abstractmethod
    async def rollback(self) -> None:
        pass


class DeliveryLinkRepository(ABC):
    @abstractmethod
    async def active_for_order(self, order_id: str) -> Optional["DeliveryLink"]:
        pass

    @abstractmethod
    async def find_by_token(self, token: str) -> Optional["DeliveryLink"]:
        pass

    @abstractmethod
    async def create(self, order_id: str, token: str) -> bool:
        pass

    @abstractmethod
    async def revoke_active(self, order_id: str, reason: str) -> int:
        pass


class PaymentEventStore(ABC):
    """Persistencia de eventos de pago.

    La decision de transicion NO vive aqui: la decide el use case
    ApplyPaymentEvent con la maquina de estados de pago. El store solo
    persiste lo decidido (dedup por event_id + guard de estado esperado).
    """

    @abstractmethod
    async def get_payment_event(self, event_id: str) -> bool:
        pass

    @abstractmethod
    async def get(self, order_id: str) -> Any:
        pass

    @abstractmethod
    async def record_payment_event(
        self,
        event_id: str,
        order_id: str,
        provider_payment_id: str,
        status: str,
    ) -> bool:
        pass

    @abstractmethod
    async def apply_payment_event(
        self,
        event_id: str,
        order_id: str,
        provider_payment_id: str,
        current: str | None,
        status: str,
        paid_at: datetime,
    ) -> bool:
        pass


class PaymentExpiryStore(ABC):
    """Primitivas de persistencia del vencimiento de pago (payment-expiry-sweep).

    Ningun filtrado temporal vive aqui: la decision de vencimiento la toma
    `is_payment_expired` en el dominio para cada candidato. La transicion se
    aplica con el guard optimista existente (`rowcount == 1`), de modo que
    dos corridas expiran una sola vez y liberan el cupon una sola vez.
    """

    @abstractmethod
    async def get(self, order_id: str) -> Optional[PortalOrder]:
        pass

    @abstractmethod
    async def list_payment_expiry_candidates(self) -> "list[PortalOrder]":
        """Orders to evaluate for expiry: `new` + `pending` + unpaid.

        State-only filter: no time predicate here. The 24 h decision is the
        domain's (`is_payment_expired`), applied to every candidate.
        """
        pass

    @abstractmethod
    async def expire_pending_payment(self, order_id: str) -> bool:
        """Apply the new/pending -> cancelled/failed transition; False if the
        optimistic guard lost (the order was already expired or paid)."""
        pass


class ReceiptVerificationStore(ABC):
    """O5/S4 — persistencia de ConfirmReceipt/RejectReceipt.

    La decision (transicion de pago, cadena de estados del pedido,
    efecto de stock y auditoria) vive en el use case; el store solo
    persiste lo decidido en una transaccion unica.

    lock_order devuelve el Order del portal (domain/order.py), que
    lleva el estado de pago (O2) y los campos de comprobante (O5/S2).
    """

    @abstractmethod
    async def enqueue_notification(
        self, order_id: str, event: str, *, at: datetime
    ) -> None:
        """US-MAIL-01: queue the status mail in the same transaction; a
        repeat of the same (order, event) is ignored."""

    @abstractmethod
    async def mark_cancelled(
        self,
        order_id: str,
        *,
        by: str,
        previous_status: str,
        reason: Optional[str],
        note: Optional[str],
        actor_id: Optional[str],
        at: datetime,
    ) -> None:
        """US-CAN-01: who cancelled, the coupon use back and an order event."""

    @abstractmethod
    async def clear_cancel_request(
        self, order_id: str, *, actor_id: Optional[str], at: datetime
    ) -> bool:
        """US-CAN-01: end a pending request of a `new` order, with its event."""

    @abstractmethod
    async def lock_order(self, order_id: str) -> Any:
        pass

    @abstractmethod
    async def lock_ingredients(
        self, ingredient_ids: List[str]
    ) -> Dict[str, Ingredient]:
        pass

    @abstractmethod
    async def apply_movements(
        self, changes: List[Tuple[Ingredient, StockMovement]]
    ) -> None:
        pass

    @abstractmethod
    async def save_receipt(
        self,
        order_id: str,
        *,
        file: str,
        content_type: str,
        size_bytes: int,
        uploaded_at: datetime,
    ) -> bool:
        pass

    @abstractmethod
    async def clear_receipt(self, order_id: str, deleted_at: datetime) -> None:
        pass

    @abstractmethod
    async def set_status(self, order_id: str, status: str) -> None:
        pass

    @abstractmethod
    async def set_payment(
        self,
        order_id: str,
        *,
        reference: Optional[str],
        status: str,
        paid_at: Optional[datetime],
    ) -> None:
        pass

    @abstractmethod
    async def record_payment_event(
        self,
        event_id: str,
        order_id: str,
        provider_payment_id: str,
        status: str,
    ) -> None:
        pass

    @abstractmethod
    async def commit(self) -> None:
        pass

    @abstractmethod
    async def rollback(self) -> None:
        pass


class DocumentRepository(ABC):
    @abstractmethod
    async def get(self, budget_id: str, content_hash: str) -> Optional[bytes]:
        pass

    @abstractmethod
    async def save(self, budget_id: str, content_hash: str, pdf: bytes) -> None:
        pass


class ImportRepository(ABC):
    @abstractmethod
    async def create_session(self, session: ImportSession) -> ImportSession:
        pass

    @abstractmethod
    async def bulk_insert_rows(
        self, import_id: str, tenant_id: str, rows: Sequence[ImportRow]
    ) -> int:
        pass

    @abstractmethod
    async def get_session(
        self, import_id: str, tenant_id: str
    ) -> Optional[ImportSession]:
        pass

    @abstractmethod
    async def list_rows(
        self,
        import_id: str,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[List[ImportRow], int]:
        pass

    @abstractmethod
    async def set_status(
        self,
        import_id: str,
        status: str,
        confirmed_at: Optional[datetime] = None,
    ) -> None:
        pass

    @abstractmethod
    async def claim_status(
        self,
        import_id: str,
        tenant_id: str,
        allowed_from: Sequence[str],
        status: str,
        confirmed_at: Optional[datetime] = None,
    ) -> bool:
        """Move the import to `status` only if it is still in `allowed_from`.

        A single conditional update, without commit: of two concurrent callers
        only one gets True, and a rollback puts the import back as it was.
        """

    @abstractmethod
    async def delete_staging_rows(self, import_id: str) -> int:
        pass

    @abstractmethod
    async def purge_expired(self, now: datetime) -> int:
        pass


class DashboardRepository(ABC):
    @abstractmethod
    async def sales_totals(self, period: DashboardPeriod) -> SalesTotals:
        pass

    @abstractmethod
    async def sales_series(
        self, period: DashboardPeriod, granularity: Granularity
    ) -> List[SalesPoint]:
        pass

    @abstractmethod
    async def status_counts(self, period: DashboardPeriod) -> List[StatusCount]:
        pass

    @abstractmethod
    async def top_products(
        self, period: DashboardPeriod, limit: int
    ) -> List[TopProduct]:
        pass

    @abstractmethod
    async def payment_split(self, period: DashboardPeriod) -> List[PaymentSplit]:
        pass


class OrderNotificationStore(ABC):
    """US-MAIL-01 T7: the dispatcher's view of the outbox (ADR 0009)."""

    @abstractmethod
    async def claim_due(
        self, *, now: datetime, limit: int
    ) -> List[ClaimedNotification]:
        """Take due rows no other dispatcher holds; counts the attempt."""

    @abstractmethod
    async def recipient(self, order_id: str) -> Optional[NotificationRecipient]:
        """None when the order's customer is not a portal user."""

    @abstractmethod
    async def pickup_point(self) -> Optional[Tuple[str, str]]:
        """(address, hours) of the shop, None while the admin has not set it."""

    @abstractmethod
    async def mark_sent(self, notification_id: str, *, now: datetime) -> None: ...

    @abstractmethod
    async def mark_skipped(self, notification_id: str) -> None: ...

    @abstractmethod
    async def mark_retry(
        self, notification_id: str, *, at: datetime, error: str
    ) -> None: ...

    @abstractmethod
    async def mark_failed(self, notification_id: str, *, error: str) -> None: ...
