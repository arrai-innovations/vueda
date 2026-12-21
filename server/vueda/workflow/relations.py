"""Match a workflow object with its object state by the text of the object's primary key.

``ObjectState`` keeps the key of the object it belongs to as text, so one table serves models with
integer, text, UUID, and composite primary keys. The text is what ``vueda.core.utils.serialized_pk``
returns. These helpers turn a primary key into that text, in Python and in SQL.

A query always casts the model's key to text. It never casts ``object_id`` to the key's type,
because every workflow shares the table, and another model's key, such as ``v1``, would fail that
cast. Comparing text with text also lets the query use the index on ``object_id``.
"""

__all__ = (
    "ObjectKeyExact",
    "ObjectKeyField",
    "ObjectStatesDescriptor",
    "ObjectStatesRel",
    "ObjectStatesRelation",
    "key_text_expression",
    "object_key_text",
)

from django.contrib.contenttypes.fields import GenericRel
from django.contrib.contenttypes.fields import GenericRelation
from django.contrib.contenttypes.fields import ReverseGenericManyToOneDescriptor
from django.contrib.contenttypes.models import ContentType
from django.db import DEFAULT_DB_ALIAS
from django.db.models import CompositePrimaryKey
from django.db.models import F
from django.db.models import Func
from django.db.models import OuterRef
from django.db.models import Q
from django.db.models import TextField
from django.db.models.expressions import Col
from django.db.models.expressions import ColPairs
from django.db.models.fields.composite import AttributeSetter
from django.db.models.functions import Cast
from django.db.models.lookups import Exact
from django.db.models.sql.where import AND
from django.utils.functional import cached_property


def object_key_text(model, value) -> str | None:
    """Return the text that an object state holds for the object of ``model`` whose primary key is ``value``.

    ``value`` is an instance of ``model`` or a primary key value. A key value can also be text, such as the
    ``"4"`` or ``'["1", "42"]'`` of a URL, and becomes the key's own type first. A composite key value is a tuple
    of its field values, in the order that the key names them, or its JSON array text.

    An instance's key goes through the same conversion. Django saves a key such as ``"007"`` or an upper-case
    UUID as the database stores it, but leaves the instance's attribute as it was set. The text always matches
    the stored row.

    The result is ``None`` when the key, or any part of a composite key, is ``None``, as it is on an unsaved
    instance. A filter on ``object_id=None`` matches no object state.

    The text is the one that ``vueda.core.utils.serialized_pk`` returns. It is built without creating an
    instance of ``model``, so the model's ``__init__`` and its ``pre_init`` and ``post_init`` receivers do not run.
    """
    if isinstance(value, model._meta.concrete_model):
        # Django's own test for a key, which also treats a key that the database has yet to fill as missing.
        if not value._is_pk_set():
            return None
        value = value.pk
    pk = model._meta.pk
    if isinstance(pk, CompositePrimaryKey):
        if not isinstance(value, (tuple, list)):
            value = pk.to_python(value)
        if value is None:
            return None
        # CompositePrimaryKey.to_python converts only text. Each part goes through its own field, so that a part
        # such as "042" or an upper-case UUID becomes the text that the object state holds.
        value = tuple(field.to_python(part) for field, part in zip(pk.fields, value, strict=True))
        if None in value:
            return None
    else:
        value = pk.to_python(value)
        if value is None:
            return None
    # value_to_string reads the key from an object's attribute. AttributeSetter is the holder that
    # CompositePrimaryKey.value_to_string gives each of its fields.
    return pk.value_to_string(AttributeSetter(pk.attname, value))


def _cols_text(cols):
    """Return the SQL text of the key in ``cols``, which holds one column or the columns of a composite key."""
    if len(cols) == 1:
        return Cast(cols[0], TextField())
    # json_build_array writes the same array text as json.dumps(..., ensure_ascii=False) when every element is
    # text, which is how CompositePrimaryKey.value_to_string writes the key.
    parts = (Cast(col, TextField()) for col in cols)
    return Cast(Func(*parts, function="json_build_array", output_field=TextField()), TextField())


def _key_fields(model):
    pk = model._meta.pk
    return pk.fields if isinstance(pk, CompositePrimaryKey) else (pk,)


def key_text_expression(model, *, outer=False):
    """Return an expression that gives the primary key of ``model`` as text.

    The text is the same as ``object_key_text`` returns for the row. ``outer`` reads the key of the outer
    query's row, for a subquery such as ``Exists(ObjectState.objects.filter(object_id=...))``.
    """
    ref = OuterRef if outer else F
    return _cols_text([ref(field.attname) for field in _key_fields(model)])


class ObjectKeyExact(Exact):
    """Compare an object key with a column of a workflow model, by casting the column to text.

    Django builds this comparison itself when a query excludes rows through ``object_states_proxy``. It
    compares ``object_id`` with the primary key of the outer row, and that key is not always text.
    """

    def as_sql(self, compiler, connection):
        rhs = self.rhs
        if isinstance(rhs, ColPairs):
            rhs = _cols_text(rhs.get_cols())
        elif isinstance(rhs, Col) and not isinstance(rhs.output_field, TextField):
            rhs = _cols_text([rhs])
        else:
            return super().as_sql(compiler, connection)
        return Exact(self.lhs, rhs).as_sql(compiler, connection)


class ObjectKeyField(TextField):
    """The ``object_id`` of ``ObjectStateProxy``: an object's primary key as text.

    Its exact lookup casts a column of another type to text before comparing.
    """


ObjectKeyField.register_lookup(ObjectKeyExact)


class ObjectStatesRel(GenericRel):
    def get_joining_fields(self):
        # ObjectStatesRelation.get_extra_restriction writes the whole join condition. A joining pair would
        # cast object_id to the type of the model's key.
        return ()


def _object_states_manager(generic_manager_cls):
    """Return a subclass of ``generic_manager_cls`` that finds an object's rows by the text of its key.

    Django's generic related manager matches ``object_id`` with the key in its Python form. That finds
    nothing for a composite key, whose Python form is a tuple.
    """

    class ObjectStatesManager(generic_manager_cls):
        def __init__(self, instance=None):
            super().__init__(instance)
            self.pk_val = object_key_text(type(instance), instance)
            self.core_filters[self.object_id_field_name] = self.pk_val

        def __call__(self, *, manager):
            return _object_states_manager(super().__call__(manager=manager).__class__)(instance=self.instance)

        def get_prefetch_querysets(self, instances, querysets=None):
            if querysets and len(querysets) != 1:
                raise ValueError("querysets argument of get_prefetch_querysets() should have a length of 1.")
            # The manager's own get_queryset filters by this one instance, so start from the queryset under it.
            queryset = querysets[0] if querysets else super(generic_manager_cls, self).get_queryset()
            queryset._add_hints(instance=instances[0])
            # A prefetch through a generic foreign key passes objects of several models here, as Django's own
            # manager allows. Group them by content type, and match each row by its key text and content type,
            # because two models can hold the same key text.
            keys_by_content_type = {}
            for obj in instances:
                content_type_id = self.get_content_type(obj).pk
                if content_type_id not in keys_by_content_type:
                    keys_by_content_type[content_type_id] = set()
                keys_by_content_type[content_type_id].add(object_key_text(type(obj), obj))
            query = Q.create(
                [
                    Q.create(
                        [
                            (f"{self.content_type_field_name}__pk", content_type_id),
                            (f"{self.object_id_field_name}__in", keys),
                        ]
                    )
                    for content_type_id, keys in keys_by_content_type.items()
                ],
                connector=Q.OR,
            )
            content_type_id_field_name = f"{self.content_type_field_name}_id"
            queryset = queryset.using(queryset._db or self._db).filter(query)
            return (
                queryset,
                lambda row: (getattr(row, self.object_id_field_name), getattr(row, content_type_id_field_name)),
                lambda obj: (object_key_text(type(obj), obj), self.get_content_type(obj).pk),
                False,
                self.prefetch_cache_name,
                False,
            )

    return ObjectStatesManager


class ObjectStatesDescriptor(ReverseGenericManyToOneDescriptor):
    """The ``object_states_proxy`` accessor, whose manager finds an object's rows by the text of its key."""

    @cached_property
    def related_manager_cls(self):
        return _object_states_manager(super().related_manager_cls)


class ObjectStatesRelation(GenericRelation):
    """The ``object_states_proxy`` relation from a workflow model to its ``ObjectStateProxy`` rows.

    Django joins a ``GenericRelation`` on ``object_id`` cast to the type of the model's key, and it
    cannot join a model with a composite key. This relation joins on the model's key cast to text.
    """

    rel_class = ObjectStatesRel

    def get_extra_restriction(self, alias, remote_alias):
        where = super().get_extra_restriction(alias, remote_alias)
        if alias is not None:
            # Without an alias, Django is building the subquery of an exclude. ObjectKeyExact then
            # compares object_id with the outer row's key.
            object_id = self.remote_field.model._meta.get_field(self.object_id_field_name)
            key = _cols_text([field.get_col(alias) for field in _key_fields(self.model)])
            where.add(Exact(object_id.get_col(remote_alias), key), AND)
        return where

    def contribute_to_class(self, cls, name, **kwargs):
        super().contribute_to_class(cls, name, **kwargs)
        setattr(cls, self.name, ObjectStatesDescriptor(self.remote_field))

    def bulk_related_objects(self, objs, using=DEFAULT_DB_ALIAS):
        content_type = ContentType.objects.db_manager(using).get_for_model(
            self.model, for_concrete_model=self.for_concrete_model
        )
        return self.remote_field.model._base_manager.db_manager(using).filter(
            **{
                self.content_type_field_name: content_type,
                f"{self.object_id_field_name}__in": [object_key_text(type(obj), obj) for obj in objs],
            }
        )
