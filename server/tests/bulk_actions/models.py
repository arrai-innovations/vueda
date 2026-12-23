# Models used to exercise bulk delete, activate, and deactivate across primary key types, and password reset emails.

import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q

from vueda.core.models import ActivatableBaseModel
from vueda.core.models import VuedaModel
from vueda.core.permissions import BaseRowLevelPermissions


class IntegerKeyGadget(VuedaModel, ActivatableBaseModel):
    name = models.CharField(max_length=255)
    # A locked gadget refuses update and delete for every user, through row-level permissions.
    locked = models.BooleanField(default=False)

    class Vueda:
        class History:
            enabled = False
            reason = "A bulk action fixture; history would add an event table and triggers it never exercises."

    class RowLevelPermissions(BaseRowLevelPermissions):
        @classmethod
        def check_instance(cls, model, obj, perm, user, perm_type) -> bool | None:
            if perm_type in ("update", "delete"):
                return not obj.locked
            return None

        @classmethod
        def check_queryset(cls, queryset, perm, user, perm_type) -> Q | bool | None:
            if perm_type in ("update", "delete"):
                return Q(locked=False)
            return None

    def __str__(self):
        return self.name


class UUIDKeyGadget(VuedaModel, ActivatableBaseModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    name = models.CharField(max_length=255)

    class Vueda:
        class History:
            enabled = False
            reason = "A bulk action fixture; history would add an event table and triggers it never exercises."

    def __str__(self):
        return self.name


class StringKeyGadget(VuedaModel, ActivatableBaseModel):
    code = models.CharField(primary_key=True, max_length=50)
    name = models.CharField(max_length=255)

    class Vueda:
        class History:
            enabled = False
            reason = "A bulk action fixture; history would add an event table and triggers it never exercises."

    def __str__(self):
        return self.name


class CompositeKeyGadget(VuedaModel, ActivatableBaseModel):
    pk = models.CompositePrimaryKey("batch", "number")
    batch = models.IntegerField()
    number = models.IntegerField()
    name = models.CharField(max_length=255)

    class Vueda:
        class History:
            enabled = False
            reason = "pghistory cannot track a composite primary key."

    def __str__(self):
        return self.name


class LookupKeyGadget(VuedaModel, ActivatableBaseModel):
    """A gadget whose viewset identifies it by ``sage_id`` instead of its integer primary key."""

    sage_id = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)

    class Vueda:
        class History:
            enabled = False
            reason = "A bulk action fixture; history would add an event table and triggers it never exercises."

    def __str__(self):
        return self.name


class InheritedKeyGadget(IntegerKeyGadget):
    """
    A gadget that extends ``IntegerKeyGadget`` through multi-table inheritance.

    Its primary key is the ``integerkeygadget_ptr`` link, which holds the parent's ``id`` value. DRF returns that
    value under ``id``.
    """

    colour = models.CharField(max_length=50)

    class Vueda:
        class History:
            enabled = False
            reason = "A bulk action fixture; history would add an event table and triggers it never exercises."


class Contractor(VuedaModel, ActivatableBaseModel):
    """A contractor who may have a user. A contractor without one has not been given a sign-in."""

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=255)
    company = models.CharField(max_length=255)
    # Nobody except a superuser may read a confidential contractor, through row-level permissions.
    confidential = models.BooleanField(default=False)

    class Vueda:
        class History:
            enabled = False
            reason = "A password reset action fixture; history would add an event table that it never exercises."

    class Meta(VuedaModel.Meta):
        default_related_name = "contractor"
        permissions = [("send_password_reset_contractor", "Can send a password reset email to a contractor")]

    class RowLevelPermissions(BaseRowLevelPermissions):
        @classmethod
        def check_instance(cls, model, obj, perm, user, perm_type) -> bool | None:
            if perm_type == "read" and obj.confidential:
                return False
            return None

    def __str__(self):
        return self.name
