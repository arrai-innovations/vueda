# Workflow models with each kind of primary key that workflow supports, other than an integer named "id".

import uuid

from django.db import models

from vueda.core.models import VuedaModel


HISTORY_REASON = "A workflow key fixture; its object states keep their own history."


class IntegerKeyTicket(VuedaModel):
    """A workflow model whose integer primary key is named ``number``, not ``id``."""

    number = models.AutoField(primary_key=True)
    name = models.CharField(max_length=255)

    class Vueda:
        class History:
            enabled = False
            reason = HISTORY_REASON

        class Workflow:
            enabled = True

    def __str__(self):
        return self.name


class TextKeyTicket(VuedaModel):
    code = models.CharField(primary_key=True, max_length=50)
    name = models.CharField(max_length=255)

    class Vueda:
        class History:
            enabled = False
            reason = HISTORY_REASON

        class Workflow:
            enabled = True

    def __str__(self):
        return self.name


class UUIDKeyTicket(VuedaModel):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    name = models.CharField(max_length=255)

    class Vueda:
        class History:
            enabled = False
            reason = HISTORY_REASON

        class Workflow:
            enabled = True

    def __str__(self):
        return self.name


class CompositeKeyTicket(VuedaModel):
    """A workflow model whose composite primary key has a text part and an integer part."""

    pk = models.CompositePrimaryKey("batch", "number")
    batch = models.CharField(max_length=50)
    number = models.IntegerField()
    name = models.CharField(max_length=255)

    class Vueda:
        class History:
            enabled = False
            reason = "pghistory cannot track a composite primary key."

        class Workflow:
            enabled = True

    def __str__(self):
        return self.name
