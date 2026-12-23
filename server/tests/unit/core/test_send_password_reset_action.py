"""
``SendPasswordResetActionViewSetMixin`` emails a password reset link to the user of one row or of several rows.

The user viewset covers rows that are users. The contractor viewset covers rows that link to a user.
"""

import re
from decimal import Decimal
from http import HTTPStatus

import pytest
from django.conf import settings as django_settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core import mail
from django.core.exceptions import ImproperlyConfigured
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import include
from django.urls import path
from django.urls import reverse
from rest_framework.permissions import BasePermission
from rest_framework.permissions import IsAuthenticated

from tests.bulk_actions.models import Contractor
from tests.bulk_actions.serializers import ContractorSerializer
from tests.bulk_actions.viewsets import ContractorViewSet
from tests.conftest import response_body
from tests.employee.serializers import UserWithGroupsSerializer
from tests.employee.viewsets import UserSendPasswordResetViewSet
from tests.store import models as store_models
from tests.store import serializers as store_serializers
from vueda import info
from vueda.core.permissions import ObjectPermissions
from vueda.core.routers import VuedaRouter
from vueda.core.viewsets import SendPasswordResetActionViewSetMixin
from vueda.core.viewsets import VuedaViewSet
from vueda.user.adapters import get_adapter
from vueda.vdq.models import QueueItem
from vueda.workflow.models import State
from vueda.workflow.models import StatePermission
from vueda.workflow.models import Workflow


SEND_TO_USER = ("employee.read_user", "employee.send_password_reset_user")
SEND_TO_CONTRACTOR = ("bulk_actions.read_contractor", "bulk_actions.send_password_reset_contractor")
SEND_TO_ORDER = ("store.read_customerorder", "store.send_password_reset_customerorder")


class NamedTenant(BasePermission):
    """Admit only a user named "Tenant"."""

    def has_permission(self, request, view):
        return request.user.name == "Tenant"


class TenantUserViewSet(UserSendPasswordResetViewSet):
    permission_classes = [NamedTenant, ObjectPermissions]


class SignedInUserViewSet(UserSendPasswordResetViewSet):
    """Has no ``ObjectPermissions`` for the mixin to replace."""

    permission_classes = [IsAuthenticated]


class CompanyEmailContractorViewSet(ContractorViewSet):
    """Sends its own email, with context from the row."""

    def send_password_reset_email(self, instance, user):
        context = {"reset_url": user.generate_reset_url(), "support_email": f"{instance.company}@domain.invalid"}
        get_adapter().send_mail(user.email, user.name, "password_reset", context)


class NoUserMethodContractorViewSet(SendPasswordResetActionViewSetMixin, VuedaViewSet):
    """Does not override ``get_password_reset_user``."""

    queryset = Contractor.objects.all()
    serializer_class = ContractorSerializer


class MixinLastContractorViewSet(VuedaViewSet, SendPasswordResetActionViewSetMixin):
    """Lists the mixin after ``VuedaViewSet``, so the mixin's ``get_permissions`` does not run."""

    queryset = Contractor.objects.all()
    serializer_class = ContractorSerializer

    def get_password_reset_user(self, instance):
        return instance.user


class ReplacedPermissionsContractorViewSet(ContractorViewSet):
    """Overrides ``get_permissions`` without the permission class that the mixin adds."""

    def get_permissions(self):
        return [IsAuthenticated()]


class OrderCustomerViewSet(SendPasswordResetActionViewSetMixin, VuedaViewSet):
    """Reaches the user of a row on a workflow-enabled model."""

    queryset = store_models.CustomerOrder.objects.all()
    serializer_class = store_serializers.CustomerOrderSerializer

    def get_password_reset_user(self, instance):
        return instance.customer.user


router = VuedaRouter()
router.register("tenant-users", TenantUserViewSet, basename="reset.tenantuser")
router.register("signed-in-users", SignedInUserViewSet, basename="reset.signedinuser")
router.register("company-contractors", CompanyEmailContractorViewSet, basename="reset.companycontractor")
router.register("no-user-method", NoUserMethodContractorViewSet, basename="reset.nousermethod")
router.register("mixin-last", MixinLastContractorViewSet, basename="reset.mixinlast")
router.register("replaced-permissions", ReplacedPermissionsContractorViewSet, basename="reset.replacedpermissions")
router.register("orders", OrderCustomerViewSet, basename="reset.order")
urlpatterns = [path("reset/", include(router.urls)), path("", include("tests.root_urls"))]


@pytest.fixture(autouse=True)
def local_routes(settings):
    settings.ROOT_URLCONF = __name__


@pytest.fixture(autouse=True)
def user_send_permission(db):
    """Create the permission that a project declares in its user model's ``Meta.permissions``."""
    return Permission.objects.create(
        content_type=ContentType.objects.get_for_model(get_user_model()),
        codename="send_password_reset_user",
        name="Can send a password reset email to a user",
    )


@pytest.fixture
def make_user(db):
    def create(name, **kwargs):
        """Create a user without a password. ``create_user`` marks the password of such a user as unusable."""
        return get_user_model().objects.create_user(
            email=f"{name.lower().replace(' ', '-')}@domain.invalid", name=name, password=None, **kwargs
        )

    return create


@pytest.fixture
def make_contractor(make_user):
    def create(name, *, has_user=True, user_is_active=True, **kwargs):
        user = make_user(name, is_active=user_is_active) if has_user else None
        return Contractor.objects.create(name=name, company="acme", user=user, **kwargs)

    return create


def send(client, basename, rows, **kwargs):
    """Request the action. One row goes to the detail URL, and a list of rows goes to the list URL."""
    if isinstance(rows, list):
        url = reverse(f"{basename}-send-password-reset")
        return client.put(url, {"pks": [row.pk for row in rows]}, format="json", **kwargs)
    return client.put(reverse(f"{basename}-send-password-reset", kwargs={"pk": rows.pk}), format="json", **kwargs)


def queued_emails():
    """Return the text of each queued email, keyed by its recipients."""
    emails = [
        (tuple(item.anymail.to.values_list("email", flat=True)), item.anymail.text) for item in QueueItem.objects.all()
    ]
    recipients = [to for to, _text in emails]
    assert len(recipients) == len(set(recipients)), f"A recipient got more than one email: {recipients}"
    return {to: text for (to,), text in emails}


def set_password_through(client, text, password):
    """Set a password with the link in an email, as the client's reset page does."""
    encoded_pk, token = re.search(r"/([^/\s]+)\?token=(\S+)", text).groups()
    return client.post(
        reverse("reset_password"),
        {"pk": encoded_pk, "token": token, "password": password, "password_confirm": password},
        format="json",
    )


def both_request_forms(row):
    """The same row through the detail URL and through the list URL."""
    return [row, [row]]


@pytest.mark.django_db
class TestSend:
    def test_one_row_sends_one_email_with_a_working_link(self, api_client, client_with_permissions, make_user):
        user = make_user("Never signed in")

        response = send(client_with_permissions(*SEND_TO_USER), "employee.userpasswordreset", user)

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data == {"detail": "Sent 1 password reset email."}
        emails = queued_emails()
        assert list(emails) == [user.email]
        assert not user.has_usable_password()
        api_client.force_authenticate(None)
        reset = set_password_through(api_client, emails[user.email], "tangerine-Kettle-42")
        assert reset.status_code == HTTPStatus.NO_CONTENT, response_body(reset)
        user.refresh_from_db()
        assert user.check_password("tangerine-Kettle-42")

    def test_several_rows_send_one_email_with_a_working_link_each(
        self, api_client, client_with_permissions, make_contractor
    ):
        contractors = [make_contractor("Ada"), make_contractor("Grace")]
        make_contractor("Not selected")

        response = send(client_with_permissions(*SEND_TO_CONTRACTOR), "bulk_actions.contractor", contractors)

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data == {"detail": "Sent 2 password reset emails."}
        emails = queued_emails()
        assert set(emails) == {contractor.user.email for contractor in contractors}
        for contractor in contractors:
            token = re.search(r"token=(\S+)", emails[contractor.user.email]).group(1)
            assert token not in response_body(response)
            api_client.force_authenticate(None)
            reset = set_password_through(api_client, emails[contractor.user.email], "tangerine-Kettle-42")
            assert reset.status_code == HTTPStatus.NO_CONTENT, response_body(reset)

    @pytest.mark.parametrize("bulk", [False, True])
    def test_a_dry_run_sends_nothing(self, client_with_permissions, make_contractor, bulk):
        contractor = make_contractor("Ada")
        client = client_with_permissions(*SEND_TO_CONTRACTOR)

        response = send(
            client, "bulk_actions.contractor", both_request_forms(contractor)[bulk], headers={"Dry-Run": "true"}
        )

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert queued_emails() == {}

    def test_a_dry_run_sends_nothing_without_vdq(self, client_with_permissions, make_contractor, monkeypatch):
        # Without VDQ, the adapter sends at once, so the rollback that ends a dry run could not stop the email.
        monkeypatch.setattr("vueda.user.adapters.apps.is_installed", lambda name: False)
        contractor = make_contractor("Ada")
        client = client_with_permissions(*SEND_TO_CONTRACTOR)

        dry_run = send(client, "bulk_actions.contractor", contractor, headers={"Dry-Run": "true"})
        sent_by_dry_run = len(mail.outbox)
        real_run = send(client, "bulk_actions.contractor", contractor)

        assert (dry_run.status_code, sent_by_dry_run) == (HTTPStatus.OK, 0)
        assert (real_run.status_code, len(mail.outbox)) == (HTTPStatus.OK, 1)

    def test_an_overridden_send_method_runs_for_each_row(self, client_with_permissions, make_contractor):
        contractors = [make_contractor("Ada"), make_contractor("Grace")]
        Contractor.objects.filter(pk=contractors[1].pk).update(company="globex")

        response = send(client_with_permissions(*SEND_TO_CONTRACTOR), "reset.companycontractor", contractors)

        assert response.status_code == HTTPStatus.OK, response_body(response)
        emails = queued_emails()
        assert "acme@domain.invalid" in emails[contractors[0].user.email]
        assert "globex@domain.invalid" in emails[contractors[1].user.email]

    def test_a_model_that_is_not_the_user_model_needs_the_user_method(self, client_with_permissions, make_contractor):
        client = client_with_permissions(*SEND_TO_CONTRACTOR)
        client.raise_request_exception = False

        response = send(client, "reset.nousermethod", make_contractor("Ada"))

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert queued_emails() == {}
        with pytest.raises(ImproperlyConfigured, match="must override get_password_reset_user"):
            NoUserMethodContractorViewSet().get_password_reset_user(Contractor())

    def test_bulk_query_count_does_not_grow_with_rows(self, client_with_permissions, make_contractor):
        contractors = [make_contractor(f"Contractor {number}") for number in range(4)]
        client = client_with_permissions(*SEND_TO_CONTRACTOR)
        dry_run = {"headers": {"Dry-Run": "true"}}
        # The first request also loads the sender's permissions, which later requests reuse.
        send(client, "bulk_actions.contractor", contractors[:1], **dry_run)

        counts = []
        for rows in (contractors[:1], contractors):
            with CaptureQueriesContext(connection) as queries:
                assert send(client, "bulk_actions.contractor", rows, **dry_run).status_code == HTTPStatus.OK
            counts.append(len(queries))

        assert counts[0] == counts[1]


@pytest.mark.django_db
class TestRefusal:
    @pytest.mark.parametrize("dry_run", [False, True])
    @pytest.mark.parametrize("bulk", [False, True])
    @pytest.mark.parametrize(
        ("refused", "reason"),
        [
            ({"is_active": False}, "This contractor is inactive."),
            ({"has_user": False}, "This contractor has no user."),
            ({"user_is_active": False}, "The user of this contractor is inactive."),
        ],
    )
    def test_a_refused_row_sends_nothing(
        self, client_with_permissions, make_contractor, refused, reason, bulk, dry_run
    ):
        refused_row = make_contractor("Refused", **refused)
        rows = [make_contractor("Accepted"), refused_row] if bulk else refused_row
        headers = {"Dry-Run": "true"} if dry_run else {}

        response = send(client_with_permissions(*SEND_TO_CONTRACTOR), "bulk_actions.contractor", rows, headers=headers)

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        errors = {str(key): value for key, value in response.data.items() if key != "serverStack"}
        assert errors == {str(refused_row.pk): [reason]}
        assert queued_emails() == {}

    def test_an_inactive_user_row_is_refused(self, client_with_permissions, make_user):
        user = make_user("Left", is_active=False)

        response = send(client_with_permissions(*SEND_TO_USER), "employee.userpasswordreset", [user])

        assert response.status_code == HTTPStatus.BAD_REQUEST, response_body(response)
        assert response.data[user.pk] == ["This user is inactive."]


@pytest.mark.django_db
class TestPermission:
    @pytest.mark.parametrize("bulk", [False, True])
    def test_update_permission_does_not_admit_the_action(self, client_with_permissions, make_contractor, bulk):
        rows = both_request_forms(make_contractor("Ada"))[bulk]
        client = client_with_permissions("bulk_actions.read_contractor", "bulk_actions.update_contractor")

        response = send(client, "bulk_actions.contractor", rows)

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
        assert queued_emails() == {}

    @pytest.mark.parametrize(("bulk", "refusal"), [(False, HTTPStatus.NOT_FOUND), (True, HTTPStatus.BAD_REQUEST)])
    def test_a_row_that_the_sender_may_not_read_is_hidden(
        self, client_with_permissions, make_contractor, bulk, refusal
    ):
        confidential = both_request_forms(make_contractor("Ada", confidential=True))[bulk]
        ordinary = both_request_forms(make_contractor("Grace"))[bulk]

        with_read = client_with_permissions(*SEND_TO_CONTRACTOR)
        without_read = client_with_permissions("bulk_actions.send_password_reset_contractor")

        assert send(with_read, "bulk_actions.contractor", confidential).status_code == refusal
        assert send(without_read, "bulk_actions.contractor", ordinary).status_code == refusal
        assert queued_emails() == {}

    @pytest.mark.parametrize("bulk", [False, True])
    def test_the_other_permission_classes_of_the_viewset_apply(self, client_with_permissions, make_user, bulk):
        rows = both_request_forms(make_user("Ada"))[bulk]

        outsider = send(client_with_permissions(*SEND_TO_USER), "reset.tenantuser", rows)
        assert queued_emails() == {}
        tenant = send(client_with_permissions(*SEND_TO_USER, name="Tenant"), "reset.tenantuser", rows)

        assert outsider.status_code == HTTPStatus.FORBIDDEN, response_body(outsider)
        assert tenant.status_code == HTTPStatus.OK, response_body(tenant)

    def test_a_viewset_without_object_permissions_still_needs_the_permission(self, client_with_permissions, make_user):
        user = make_user("Ada")

        response = send(client_with_permissions("employee.read_user"), "reset.signedinuser", user)

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)

    @pytest.mark.parametrize("dry_run", [False, True])
    @pytest.mark.parametrize("bulk", [False, True])
    @pytest.mark.parametrize("basename", ["reset.mixinlast", "reset.replacedpermissions"])
    def test_a_viewset_that_drops_the_permission_class_cannot_run_the_action(
        self, client_with_permissions, make_contractor, caplog, basename, bulk, dry_run
    ):
        rows = both_request_forms(make_contractor("Ada"))[bulk]
        # The permission classes of both viewsets admit this user, so the request reaches the action.
        client = client_with_permissions("bulk_actions.read_contractor", "bulk_actions.update_contractor")
        headers = {"Dry-Run": "true"} if dry_run else {}
        client.raise_request_exception = False

        response = send(client, basename, rows, headers=headers)

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR, response_body(response)
        assert "get_permissions() must return SendPasswordResetPermissions" in caplog.text
        assert queued_emails() == {}

    def test_the_mixin_leaves_other_actions_to_the_viewset_permissions(self, client_with_permissions, make_contractor):
        contractor = make_contractor("Ada")
        url = reverse("bulk_actions.contractor-detail", kwargs={"pk": contractor.pk})

        response = client_with_permissions(*SEND_TO_CONTRACTOR).patch(url, {"name": "Changed"}, format="json")

        assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)


@pytest.mark.django_db
class TestWorkflowState:
    @pytest.fixture
    def send_permission(self):
        return Permission.objects.create(
            content_type=ContentType.objects.get_for_model(store_models.CustomerOrder),
            codename="send_password_reset_customerorder",
            name="Can send a password reset email to an order's customer",
        )

    @pytest.fixture
    def order(self, make_user):
        order_state, _ = store_models.OrderState.objects.get_or_create(code="new", defaults={"name": "New"})
        order = store_models.CustomerOrder.objects.create(
            order_number=Decimal("19551"),
            customer=store_models.Customer.objects.create(user=make_user("Customer")),
            order_state=order_state,
            shipping_method="free",
        )
        # The store fixtures ship state rules of their own.
        StatePermission.objects.filter(state__workflow__content_type=order.get_content_type()).delete()
        return order

    @pytest.mark.parametrize("bulk", [False, True])
    def test_a_sender_without_update_can_send(self, client_with_permissions, send_permission, order, bulk):
        response = send(client_with_permissions(*SEND_TO_ORDER), "reset.order", both_request_forms(order)[bulk])

        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert list(queued_emails()) == [order.customer.user.email]

    @pytest.mark.parametrize(("bulk", "refusal"), [(False, HTTPStatus.FORBIDDEN), (True, HTTPStatus.BAD_REQUEST)])
    def test_a_state_that_denies_the_permission_refuses_the_row(
        self, client_with_permissions, send_permission, order, bulk, refusal
    ):
        group = Group.objects.create(name="Order desk")
        StatePermission.objects.create(
            state=State.objects.get(workflow=Workflow.objects.get(content_type=order.get_content_type()), code="new"),
            permission=send_permission,
            group=group,
            grant_or_deny=False,
        )
        client = client_with_permissions(*SEND_TO_ORDER, groups=[group.name])

        response = send(client, "reset.order", both_request_forms(order)[bulk])

        assert response.status_code == refusal, response_body(response)
        assert queued_emails() == {}


@pytest.mark.django_db
class TestAvailability:
    @pytest.fixture(autouse=True)
    def register_user(self):
        info.registration.get_empty_registry()
        info.register(UserWithGroupsSerializer, UserSendPasswordResetViewSet)
        yield
        info.registration.get_empty_registry()

    @pytest.mark.parametrize(
        ("permission", "offered"),
        [("employee.send_password_reset_user", True), ("employee.update_user", False)],
    )
    def test_the_action_lists_offer_it_only_to_a_sender(self, client_with_permissions, make_user, permission, offered):
        user = make_user("Ada")
        client = client_with_permissions("employee.read_user", permission)

        model_info = client.get(
            reverse("info.model_info-detail", args=("employee", "user")),
            data={django_settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: "model_actions"},
        )
        detail = client.get(
            reverse("employee.userpasswordreset-detail", kwargs={"pk": user.pk}),
            data={django_settings.REST_FLEX_FIELDS2["FIELDS_PARAM"]: "id,available_actions"},
        )

        assert model_info.status_code == HTTPStatus.OK, response_body(model_info)
        assert detail.status_code == HTTPStatus.OK, response_body(detail)
        model_actions = {entry["name"]: entry["method_names"] for entry in model_info.data["model_actions"]}
        assert ("send-password-reset" in detail.data["available_actions"]) is offered
        assert model_actions.get("send-password-reset") == (["put"] if offered else None)
