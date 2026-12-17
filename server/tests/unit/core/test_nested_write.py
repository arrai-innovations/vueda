"""
Regression test for the delete/create ordering in FlexFieldsWriteableNestedSerializerMixin.update.

When submitting nested (inline) data via multipart form encoding, DRF's parse_html_list()
builds a fresh list on every call to get_initial().  This means the pk mutation
(data['pk'] = related_instance.pk) written by update_or_create_reverse_relations into one
call's list does NOT appear in the list returned by the next call inside
delete_reverse_relations_if_need.

With the original drf_writable_nested order — create first, then delete — the newly
created objects are absent from current_ids and are therefore deleted immediately after
being created.  The fixed order (delete first, then create) avoids the problem entirely.
"""

import json
from typing import ClassVar

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import serializers
from rest_framework import status

from tests.conftest import BaseTestGroupMixin
from tests.conftest import BaseTestUserMixin
from tests.conftest import response_body
from tests.store import models as store_models
from tests.store import serializers as store_serializers
from tests.utils import FakeRequest
from tests.utils import FakeView
from vueda.core.serializers import VuedaReadonlySerializer
from vueda.core.serializers import VuedaSerializer


@pytest.mark.django_db
class TestCreateIssueExpectedFailure:
    @pytest.mark.xfail(
        strict=True,
        reason=(
            "drf_writable_nested.NestedUpdateMixin runs update_or_create_reverse_relations "
            "before delete_reverse_relations_if_need. With multipart data, parse_html_list() "
            "returns a fresh list on each get_initial() call, so the pk mutation written by "
            "the create step is invisible to the delete step and newly created inline objects "
            "are immediately deleted. If this test unexpectedly passes, drf-writable-nested "
            "has fixed the issue, and the customized update function should no longer be needed. "
            "https://github.com/arrai-innovations/vueda/blob/cf87918ce6c42409248d8fba0355cb0712f6aaa3/server/vueda/core/serializers/__init__.py#L160-L178"
        ),
    )
    def test_new_inline_survives_update_with_existing_inline(self, api_client):
        invoice = store_models.Invoice.objects.create(name="Test Invoice")
        existing_line = store_models.InvoiceLine.objects.create(
            invoice=invoice,
            name="Existing Line",
            amount="10.00",
        )
        url = reverse("store.invoice-base-detail", kwargs={"pk": invoice.pk})
        response = api_client.patch(
            url,
            data={
                "invoice_lines[0]id": str(existing_line.pk),
                "invoice_lines[0]name": existing_line.name,
                "invoice_lines[0]amount": str(existing_line.amount),
                "invoice_lines[1]name": "New Line",
                "invoice_lines[1]amount": "20.00",
            },
            format="multipart",
        )
        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert store_models.InvoiceLine.objects.filter(invoice=invoice).count() == 2  # noqa: PLR2004


@pytest.mark.django_db
class TestNestedWriteHistoryAnnotation(BaseTestUserMixin, BaseTestGroupMixin):
    """
    A row written through a writable-nested field must publish its revision, not just one written
    through the view's own serializer. The write returns the instance it created, which carries no
    annotation, so the serializer re-reads it.
    """

    groups_to_create: ClassVar[dict] = {
        "Invoice Updater": [
            ("store", "Invoice", "update"),
            ("store", "InvoiceLine", "list"),
        ]
    }

    users_to_create: ClassVar[dict] = {
        "invoice_updater@domain.invalid": {
            "name": "Invoice Updater",
            "password": "testpass",
            "groups": ["Invoice Updater"],
        }
    }

    def test_new_nested_invoice_line_has_a_revision(self, api_client):
        user = self.users["invoice_updater@domain.invalid"]
        api_client.force_authenticate(user=user)

        invoice = store_models.Invoice.objects.create(name="Test Invoice")

        url = reverse("store.invoice-detail", kwargs={"pk": invoice.pk})
        response = api_client.patch(
            url,
            data={
                "invoice_lines[0]name": "New Line",
                "invoice_lines[0]amount": "20.00",
            },
            format="multipart",
        )
        assert response.status_code == status.HTTP_200_OK
        [line] = response.data["invoice_lines"]
        assert line["object_revision"] is not None


@pytest.mark.django_db
class TestCreateIssue(BaseTestUserMixin, BaseTestGroupMixin):
    groups_to_create: ClassVar[dict] = {
        "Invoice Updater": [
            ("store", "Invoice", "update"),
            ("store", "InvoiceLine", "list"),
        ]
    }

    users_to_create: ClassVar[dict] = {
        "invoice_updater@domain.invalid": {
            "name": "Invoice Updater",
            "password": "testpass",
            "groups": ["Invoice Updater"],
        }
    }

    def test_new_inline_survives_update_with_existing_inline(self, api_client):
        """
        Submitting multipart data that keeps an existing inline AND adds a new one must
        leave both lines in the database.

        With the buggy (original) order:
          1. update_or_create_reverse_relations creates NewLine (pk=Y) and writes
             data['pk'] = Y into its own copy of the parsed list.
          2. delete_reverse_relations_if_need re-parses the QueryDict and gets a
             fresh list where NewLine still has no pk, so current_ids = [existing_pk].
             The query deletes everything whose pk is not in [existing_pk], which
             includes the just-created NewLine.

        With the fixed order (delete first):
          1. delete_reverse_relations_if_need sees current_ids = [existing_pk] and
             deletes nothing (no other lines exist yet).
          2. update_or_create_reverse_relations creates NewLine safely.
        """
        user = self.users["invoice_updater@domain.invalid"]
        api_client.force_authenticate(user=user)

        invoice = store_models.Invoice.objects.create(name="Test Invoice")
        existing_line = store_models.InvoiceLine.objects.create(
            invoice=invoice,
            name="Existing Line",
            amount="10.00",
        )

        url = reverse("store.invoice-detail", kwargs={"pk": invoice.pk})
        response = api_client.patch(
            url,
            data={
                # Keep the existing line by including its pk.
                "invoice_lines[0]id": str(existing_line.pk),
                "invoice_lines[0]name": existing_line.name,
                "invoice_lines[0]amount": str(existing_line.amount),
                # Add a brand-new line with no pk.
                "invoice_lines[1]name": "New Line",
                "invoice_lines[1]amount": "20.00",
            },
            format="multipart",
        )
        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert store_models.InvoiceLine.objects.filter(invoice=invoice).count() == 2  # noqa: PLR2004


@pytest.mark.django_db
class TestNestedInlineRemoval(BaseTestUserMixin, BaseTestGroupMixin):
    groups_to_create: ClassVar[dict] = {
        "Invoice Updater": [
            ("store", "Invoice", "update"),
            ("store", "Invoice", "create"),
            ("store", "InvoiceLine", "list"),
        ],
    }
    users_to_create: ClassVar[dict] = {
        "invoice_updater@domain.invalid": {
            "name": "Invoice Updater",
            "password": "testpass",
            "groups": ["Invoice Updater"],
        },
    }

    @pytest.mark.parametrize("kept_indexes", [[1], [], [0, 1]], ids=["remove-one", "remove-all", "clear-mark"])
    @pytest.mark.parametrize("body_format", ["json", "multipart"])
    def test_parent_update_deletes_only_omitted_children(self, api_client, kept_indexes, body_format):
        api_client.force_authenticate(user=self.users["invoice_updater@domain.invalid"])
        invoice = store_models.Invoice.objects.create(name="Test Invoice")
        lines = [
            store_models.InvoiceLine.objects.create(invoice=invoice, name="First line", amount="10.00"),
            store_models.InvoiceLine.objects.create(invoice=invoice, name="Second line", amount="20.00"),
        ]
        other_invoice = store_models.Invoice.objects.create(name="Other Invoice")
        other_line = store_models.InvoiceLine.objects.create(invoice=other_invoice, name="Other line", amount="30.00")
        # Marking a row omits it from the array; clearing the mark includes it again.
        # This user can update the parent and has no child-model permissions.
        payload = {
            "invoice_lines": [
                {"id": lines[index].pk, "name": lines[index].name, "amount": str(lines[index].amount)}
                for index in kept_indexes
            ],
        }
        if body_format == "multipart":
            payload = {key: json.dumps(value) for key, value in payload.items()}
            payload["__vueda_multipart"] = json.dumps({"version": 1, "files": {}})
        response = api_client.patch(
            reverse("store.invoice-detail", kwargs={"pk": invoice.pk}),
            data=payload,
            format=body_format,
        )
        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert set(store_models.InvoiceLine.objects.filter(invoice=invoice).values_list("pk", flat=True)) == {
            lines[index].pk for index in kept_indexes
        }
        assert store_models.InvoiceLine.objects.filter(pk=other_line.pk).exists()

    def test_parent_update_leaves_another_parents_child_unchanged(self, api_client):
        """A child pk that belongs to another parent fails like an unknown key, and leaves that row alone."""
        api_client.force_authenticate(user=self.users["invoice_updater@domain.invalid"])
        invoice = store_models.Invoice.objects.create(name="Test Invoice")
        other_invoice = store_models.Invoice.objects.create(name="Other Invoice")
        other_line = store_models.InvoiceLine.objects.create(invoice=other_invoice, name="Other line", amount="30.00")

        response = api_client.patch(
            reverse("store.invoice-detail", kwargs={"pk": invoice.pk}),
            data={"invoice_lines": [{"id": other_line.pk, "name": "Taken line", "amount": "1.00"}]},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["invoice_lines"] == [{"id": [f"Object with pk={other_line.pk} does not exist."]}]
        other_line.refresh_from_db()
        assert other_line.invoice_id == other_invoice.pk
        assert other_line.name == "Other line"
        assert not store_models.InvoiceLine.objects.filter(invoice=invoice).exists()

    def test_parent_create_leaves_another_parents_child_unchanged(self, api_client):
        """A create refuses a child pk from another parent, and leaves that row alone."""
        api_client.force_authenticate(user=self.users["invoice_updater@domain.invalid"])
        other_invoice = store_models.Invoice.objects.create(name="Other Invoice")
        other_line = store_models.InvoiceLine.objects.create(invoice=other_invoice, name="Other line", amount="30.00")

        response = api_client.post(
            reverse("store.invoice-list"),
            data={
                "name": "New Invoice",
                "invoice_lines": [{"id": other_line.pk, "name": "Taken line", "amount": "1.00"}],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.data["invoice_lines"] == [{"id": [f"Object with pk={other_line.pk} does not exist."]}]
        assert not store_models.Invoice.objects.filter(name="New Invoice").exists()
        other_line.refresh_from_db()
        assert other_line.invoice_id == other_invoice.pk
        assert other_line.name == "Other line"

    def test_parent_validation_keys_row_errors_by_row_index(self, api_client):
        """
        While the parent validates, a row error arrives in an object keyed by the row's index, not in a list.

        DRF builds this shape when ``LIST_SERIALIZER_ERRORS_AS_DICT`` is true, its default. The client turns
        each key back into a list index, so a change to this shape changes which row shows the error.
        """
        api_client.force_authenticate(user=self.users["invoice_updater@domain.invalid"])
        invoice = store_models.Invoice.objects.create(name="Test Invoice")

        response = api_client.patch(
            reverse("store.invoice-detail", kwargs={"pk": invoice.pk}),
            data={
                "invoice_lines": [
                    {"name": "First line", "amount": "10.00"},
                    {"name": "Second line", "amount": "not a number"},
                ],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert response.json()["invoice_lines"] == {"1": {"amount": ["A valid number is required."]}}


class _CustomerReadonlySerializer(VuedaReadonlySerializer):
    class Meta(VuedaReadonlySerializer.Meta):
        model = store_models.Customer
        fields = ["id", "user"] + VuedaSerializer.Meta.fields


class _CartWithReadonlyCustomerSerializer(VuedaSerializer):
    customer = _CustomerReadonlySerializer(required=False)

    class Meta(VuedaSerializer.Meta):
        model = store_models.Cart
        fields = ["id", "customer", "reserved_until"] + VuedaSerializer.Meta.fields


class _CartExpandingReadonlyCustomerSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.Cart
        fields = ["id", "customer", "reserved_until"] + VuedaSerializer.Meta.fields
        expandable_fields = {"customer": (_CustomerReadonlySerializer, {})}


@pytest.mark.django_db
class TestReadonlyForwardRelation(BaseTestUserMixin):
    """A read-only nested serializer on a forward foreign key never takes part in the save."""

    users_to_create: ClassVar[dict] = {
        "cart_owner@domain.invalid": {"name": "Cart Owner", "password": "testpass", "groups": []},
        "other_customer@domain.invalid": {"name": "Other Customer", "password": "testpass", "groups": []},
    }

    def _serializer(self, instance, data, method):
        request = FakeRequest({}, data, method)
        queryset = store_models.Cart.objects.filter(pk=instance.pk) if instance else None
        view = FakeView(request, _CartWithReadonlyCustomerSerializer, queryset=queryset)
        return _CartWithReadonlyCustomerSerializer(
            instance, data=data, partial=method == "PATCH", context={"request": request, "view": view}
        )

    @pytest.mark.parametrize(
        "sends_customer",
        [False, True],
        ids=["body-omits-relation", "body-sends-relation"],
    )
    def test_update_saves_and_keeps_the_foreign_key(self, sends_customer):
        customer = store_models.Customer.objects.create(user=self.users["cart_owner@domain.invalid"])
        other = store_models.Customer.objects.create(user=self.users["other_customer@domain.invalid"])
        cart = store_models.Cart.objects.create(customer=customer)
        data = {"reserved_until": "10:00"}
        if sends_customer:
            data["customer"] = {"id": other.pk}

        serializer = self._serializer(cart, data, "PATCH")
        assert serializer.is_valid(), serializer.errors
        serializer.save()

        cart.refresh_from_db()
        assert cart.customer_id == customer.pk
        assert str(cart.reserved_until) == "10:00:00"

    def test_create_keeps_a_foreign_key_passed_to_save(self):
        customer = store_models.Customer.objects.create(user=self.users["cart_owner@domain.invalid"])

        serializer = self._serializer(None, {"reserved_until": "10:00"}, "POST")
        assert serializer.is_valid(), serializer.errors
        cart = serializer.save(customer=customer)

        assert cart.customer_id == customer.pk

    def test_update_through_an_expanded_readonly_relation_keeps_the_foreign_key(self):
        customer = store_models.Customer.objects.create(user=self.users["cart_owner@domain.invalid"])
        cart = store_models.Cart.objects.create(customer=customer)
        data = {"reserved_until": "10:00"}
        request = FakeRequest({settings.REST_FLEX_FIELDS2["EXPAND_PARAM"]: ["customer"]}, data, "PATCH")
        view = FakeView(
            request, _CartExpandingReadonlyCustomerSerializer, queryset=store_models.Cart.objects.filter(pk=cart.pk)
        )
        serializer = _CartExpandingReadonlyCustomerSerializer(
            cart, data=data, partial=True, context={"request": request, "view": view}
        )

        assert serializer.is_valid(), serializer.errors
        serializer.save()

        cart.refresh_from_db()
        assert cart.customer_id == customer.pk
        assert str(cart.reserved_until) == "10:00:00"


class _ParcelLabelSerializer(serializers.ModelSerializer):
    class Meta:
        model = store_models.ParcelLabel
        fields = ["id", "tracking_number"]


class _ParcelWithOptionalLabelSerializer(VuedaSerializer):
    label = _ParcelLabelSerializer(required=False, allow_null=True)

    class Meta(VuedaSerializer.Meta):
        model = store_models.Parcel
        fields = ["id", "reference", "label"] + VuedaSerializer.Meta.fields


@pytest.mark.django_db
class TestReverseOneToOneRemoval:
    """
    A parent update changes its reverse one-to-one child according to the value that the request sends.
    The client's singular inline removes a saved child by sending ``null``.
    """

    def _save(self, parcel, data):
        request = FakeRequest({}, data, "PATCH")
        view = FakeView(
            request, _ParcelWithOptionalLabelSerializer, queryset=store_models.Parcel.objects.filter(pk=parcel.pk)
        )
        serializer = _ParcelWithOptionalLabelSerializer(
            parcel, data=data, partial=True, context={"request": request, "view": view}
        )
        assert serializer.is_valid(), serializer.errors
        serializer.save()

    def test_null_deletes_the_child(self):
        parcel = store_models.Parcel.objects.create(reference="P-1")
        store_models.ParcelLabel.objects.create(parcel=parcel, tracking_number="T-1")

        self._save(parcel, {"label": None})

        assert not store_models.ParcelLabel.objects.filter(parcel=parcel).exists()

    def test_omitted_key_keeps_the_child(self):
        parcel = store_models.Parcel.objects.create(reference="P-1")
        label = store_models.ParcelLabel.objects.create(parcel=parcel, tracking_number="T-1")

        self._save(parcel, {"reference": "P-2"})

        label.refresh_from_db()
        assert label.parcel_id == parcel.pk
        assert label.tracking_number == "T-1"


class _ParcelLabelVuedaSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.ParcelLabel
        fields = ["id", "tracking_number"] + VuedaSerializer.Meta.fields


class _ParcelWithVuedaLabelSerializer(VuedaSerializer):
    label = _ParcelLabelVuedaSerializer(required=False, allow_null=True)

    class Meta(VuedaSerializer.Meta):
        model = store_models.Parcel
        fields = ["id", "reference", "label"] + VuedaSerializer.Meta.fields


class _ParcelLabelWithoutIdSerializer(VuedaSerializer):
    class Meta(VuedaSerializer.Meta):
        model = store_models.ParcelLabel
        fields = ["tracking_number"] + VuedaSerializer.Meta.fields


class _ParcelWithLabelWithoutIdSerializer(VuedaSerializer):
    label = _ParcelLabelWithoutIdSerializer(required=False, allow_null=True)

    class Meta(VuedaSerializer.Meta):
        model = store_models.Parcel
        fields = ["id", "reference", "label"] + VuedaSerializer.Meta.fields


def _invalid_field_messages(errors):
    return [str(message) for message in errors]


@pytest.mark.django_db
class TestNestedUnknownKeys(BaseTestUserMixin, BaseTestGroupMixin):
    """A nested row whose serializer uses NoExtraFieldsSerializerMixin rejects a key that the row does not declare."""

    groups_to_create: ClassVar[dict] = {
        "Invoice Writer": [
            ("store", "Invoice", "update"),
            ("store", "Invoice", "create"),
            ("store", "Invoice", "read"),
            ("store", "InvoiceLine", "list"),
        ],
    }
    users_to_create: ClassVar[dict] = {
        "invoice_writer@domain.invalid": {
            "name": "Invoice Writer",
            "password": "testpass",
            "groups": ["Invoice Writer"],
        },
    }

    def _client(self, api_client):
        api_client.force_authenticate(user=self.users["invoice_writer@domain.invalid"])
        return api_client

    def test_update_rejects_unknown_key_in_list_row(self, api_client):
        invoice = store_models.Invoice.objects.create(name="Test Invoice")

        response = self._client(api_client).patch(
            reverse("store.invoice-detail", kwargs={"pk": invoice.pk}),
            data={
                "invoice_lines": [
                    {"name": "First line", "amount": "1.00"},
                    {"name": "Second line", "amount": "2.00", "bogus": 1},
                ],
            },
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        # DRF reports a row of a list relation under its index, as an object key.
        assert set(response.data["invoice_lines"]) == {1}
        row_errors = response.data["invoice_lines"][1]
        assert set(row_errors) == {"bogus"}
        assert _invalid_field_messages(row_errors["bogus"])[0].startswith("Invalid field.  Valid fields are ")
        assert not store_models.InvoiceLine.objects.filter(invoice=invoice).exists()

    def test_create_rejects_unknown_key_in_list_row(self, api_client):
        response = self._client(api_client).post(
            reverse("store.invoice-list"),
            data={"name": "New Invoice", "invoice_lines": [{"name": "Line", "amount": "1.00", "bogus": 1}]},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert set(response.data["invoice_lines"]) == {0}
        assert set(response.data["invoice_lines"][0]) == {"bogus"}
        assert not store_models.Invoice.objects.filter(name="New Invoice").exists()
        assert not store_models.InvoiceLine.objects.exists()

    @pytest.mark.parametrize("body_format", ["multipart-keys", "multipart-json"])
    def test_multipart_update_rejects_unknown_key_in_list_row(self, api_client, body_format):
        invoice = store_models.Invoice.objects.create(name="Test Invoice")
        if body_format == "multipart-keys":
            payload = {
                "invoice_lines[0]name": "Line",
                "invoice_lines[0]amount": "1.00",
                "invoice_lines[0]bogus": "1",
            }
        else:
            payload = {
                "invoice_lines": json.dumps([{"name": "Line", "amount": "1.00", "bogus": 1}]),
                "__vueda_multipart": json.dumps({"version": 1, "files": {}}),
            }

        response = self._client(api_client).patch(
            reverse("store.invoice-detail", kwargs={"pk": invoice.pk}), data=payload, format="multipart"
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST, response_body(response)
        assert set(response.data["invoice_lines"]) == {0}
        assert set(response.data["invoice_lines"][0]) == {"bogus"}
        assert not store_models.InvoiceLine.objects.filter(invoice=invoice).exists()

    def test_update_accepts_rows_that_the_detail_response_returns(self, api_client):
        """The client's inline form sends each loaded row back with every key that the detail response gave it."""
        client = self._client(api_client)
        invoice = store_models.Invoice.objects.create(name="Test Invoice")
        store_models.InvoiceLine.objects.create(invoice=invoice, name="First line", amount="10.00")
        detail_url = reverse("store.invoice-detail", kwargs={"pk": invoice.pk})
        loaded = client.get(detail_url)
        assert loaded.status_code == status.HTTP_200_OK, response_body(loaded)
        rows = loaded.data["invoice_lines"]
        rows[0]["name"] = "Renamed line"

        response = client.patch(
            detail_url,
            data={"invoice_lines": [*rows, {"name": "New line", "amount": "2.00"}]},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        assert sorted(store_models.InvoiceLine.objects.filter(invoice=invoice).values_list("name", flat=True)) == [
            "New line",
            "Renamed line",
        ]

    def test_update_accepts_pk_in_list_row(self, api_client):
        invoice = store_models.Invoice.objects.create(name="Test Invoice")
        line = store_models.InvoiceLine.objects.create(invoice=invoice, name="First line", amount="10.00")

        response = self._client(api_client).patch(
            reverse("store.invoice-detail", kwargs={"pk": invoice.pk}),
            data={"invoice_lines": [{"pk": line.pk, "name": "Renamed line", "amount": "10.00"}]},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK, response_body(response)
        line.refresh_from_db()
        assert line.name == "Renamed line"
        assert line.invoice_id == invoice.pk


@pytest.mark.django_db
class TestNestedUnknownKeysSingleRelation:
    def _serializer(self, serializer_class, parcel, data, method="PATCH"):
        request = FakeRequest({}, data, method)
        view = FakeView(request, serializer_class, queryset=store_models.Parcel.objects.filter(pk=parcel.pk))
        return serializer_class(
            parcel, data=data, partial=method == "PATCH", context={"request": request, "view": view}
        )

    def test_vueda_child_rejects_unknown_key(self):
        parcel = store_models.Parcel.objects.create(reference="P-1")
        serializer = self._serializer(
            _ParcelWithVuedaLabelSerializer, parcel, {"label": {"tracking_number": "T-1", "bogus": 1}}
        )

        assert not serializer.is_valid()
        assert set(serializer.errors["label"]) == {"bogus"}
        assert not store_models.ParcelLabel.objects.filter(parcel=parcel).exists()

    def test_vueda_child_accepts_formatted_name(self):
        parcel = store_models.Parcel.objects.create(reference="P-1")
        label = store_models.ParcelLabel.objects.create(parcel=parcel, tracking_number="T-1")
        serializer = self._serializer(
            _ParcelWithVuedaLabelSerializer,
            parcel,
            {"label": {"id": label.pk, "tracking_number": "T-2", "formatted_name": str(label)}},
        )

        assert serializer.is_valid(), serializer.errors
        serializer.save()
        label.refresh_from_db()
        assert label.tracking_number == "T-2"

    @pytest.mark.parametrize("method", ["PATCH", "PUT"])
    def test_vueda_child_accepts_primary_key_name_that_it_does_not_declare(self, method):
        """
        drf-writable-nested adds the primary key's name to a reverse one-to-one row before the save validates the
        row again. A row serializer whose fields leave out ``id`` still accepts it.
        """
        parcel = store_models.Parcel.objects.create(reference="P-1")
        store_models.ParcelLabel.objects.create(parcel=parcel, tracking_number="T-1")
        serializer = self._serializer(
            _ParcelWithLabelWithoutIdSerializer,
            parcel,
            {"reference": "P-1", "label": {"tracking_number": "T-2"}},
            method=method,
        )

        assert serializer.is_valid(), serializer.errors
        serializer.save()
        # The save replaces the label with a new row, so the test reads the label through the parcel.
        assert store_models.ParcelLabel.objects.get(parcel=parcel).tracking_number == "T-2"

    def test_plain_drf_child_drops_unknown_key(self):
        """A nested serializer that does not use NoExtraFieldsSerializerMixin keeps DRF's behavior."""
        parcel = store_models.Parcel.objects.create(reference="P-1")
        serializer = self._serializer(
            _ParcelWithOptionalLabelSerializer, parcel, {"label": {"tracking_number": "T-1", "bogus": 1}}
        )

        assert serializer.is_valid(), serializer.errors
        serializer.save()
        assert store_models.ParcelLabel.objects.get(parcel=parcel).tracking_number == "T-1"


@pytest.mark.django_db
class TestSaveTimeSerializerForExpandedRelation:
    """The serializer that saves an expanded relation's row is built with the expansion's own arguments."""

    def test_save_time_serializer_matches_parent_time_serializer(self):
        user = get_user_model().objects.create(email="cart_owner@domain.invalid")
        cart = store_models.Cart.objects.create(customer=store_models.Customer.objects.create(user=user))
        product = store_models.Product.objects.create(
            distributor=store_models.Distributor.objects.create(name="Test Distributor"),
            name="Test Product",
            tangible_type=store_models.TangibleType.objects.get(code="physical"),
            order_between=(1, 10),
        )
        option_type = store_models.OptionType.objects.get(code="size")
        product_option = store_models.ProductOption.objects.create(
            product=product,
            option_type=option_type,
            name="Test Option",
            sku="TEST-SKU-001",
            gtin="0000000000001",
            price="9.99",
        )
        cart_item = store_models.CartItem.objects.create(cart=cart, product_option=product_option, quantity=1)
        row = {
            "disabled": False,
            "gtin": product_option.gtin,
            "id": product_option.pk,
            "name": product_option.name,
            "option_type": option_type.pk,
            "price": str(product_option.price),
            "product": product.pk,
            "sku": product_option.sku,
        }
        data = {"quantity": 2, "cart": cart.pk, "product_option": row}
        request = FakeRequest({settings.NESTED_WRITE_PARAM: "product_option"}, data, "PUT")
        view = FakeView(
            request,
            store_serializers.CartItemSerializer,
            action="update",
            queryset=store_models.CartItem.objects.all(),
        )
        serializer = store_serializers.CartItemSerializer(
            cart_item, data=data, context={"request": request, "view": view}
        )
        assert serializer.is_valid(), serializer.errors
        parent_time = serializer.fields["product_option"]

        save_time = serializer._get_serializer_for_field(parent_time, instance=product_option, data=row)

        assert save_time._flex_options_base == parent_time._flex_options_base
        assert set(save_time.fields) == set(parent_time.fields)
        assert "quantity_available" not in save_time.fields
        assert save_time.is_valid(), save_time.errors
