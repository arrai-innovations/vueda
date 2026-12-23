import asyncio
import contextlib
import hashlib
import importlib
import io
import os
import secrets
import string
import time
from collections.abc import Iterable
from http import HTTPStatus
from pprint import pformat
from typing import ClassVar

import pytest
from allauth.mfa import app_settings as mfa_settings
from allauth.mfa.totp.internal.auth import format_hotp_value
from allauth.mfa.totp.internal.auth import hotp_value
from django import db
from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.management import call_command
from django.db import models
from django.db.models import Q
from django.test import RequestFactory
from django.test import TransactionTestCase
from django.urls import reverse
from psycopg import connect
from psycopg import sql
from rest_framework.test import APIClient

from tests.utils import object_revision_of
from vueda.user.management.commands.makevuedamigrations import Command as MakeVuedaMigrationsCommand


# Django colors command output only when it writes to a terminal. Tests that read command output would then pass in
# CI and fail in a terminal, so command output stays plain in every test.
os.environ["DJANGO_COLORS"] = "nocolor"


POSTGRES_MAX_DB_NAME_LENGTH = 63


def response_body(response):
    """Return the best available representation of a response body for assertion messages.

    A streaming response, such as a ``FileResponse``, has no ``content``, and reading its
    ``streaming_content`` would consume the stream the test may still hold open. It is described by
    its class, status and content type instead.
    """
    if hasattr(response, "data"):
        if isinstance(response.data, str) and "Traceback" in response.data:
            return response.data
        return pformat(response.data)
    if getattr(response, "streaming", False):
        return (
            f"<{type(response).__name__} status_code={response.status_code} "
            f"content_type={response.get('Content-Type')!r}, streaming content not read>"
        )
    try:
        return response.json()
    except (ValueError, AttributeError):
        return response.content


TOTP_SECRET = "JBSWY3DPEHPK3PXP"
"""The authenticator secret that test TOTP devices share, so a test can compute their current code."""


def current_totp_code(secret, steps=0):
    """Return the authenticator app code for ``secret``, ``steps`` 30-second time steps after the current one."""
    return format_hotp_value(hotp_value(secret, int(time.time()) // mfa_settings.TOTP_PERIOD + steps))


def generated_password():
    """
    Return a new password that passes VUEDA's default password validators.

    The password is four random digits, then four random lowercase and four random uppercase letters. A test that
    checks password rules, or needs a password other than ``TEST_PASSWORD``, uses one of these. Nothing in the
    code base is a password that someone could try against a site.
    """
    alphabets = [string.digits] * 4 + [string.ascii_lowercase] * 4 + [string.ascii_uppercase] * 4
    return "".join(secrets.choice(alphabet) for alphabet in alphabets)


# The password of every user that a test fixture creates, unless the test names another. It is generated once when
# the test process starts, so each pytest-xdist worker has its own value for the whole run.
TEST_PASSWORD = generated_password()


def sign_in(client, user, password=TEST_PASSWORD):
    """Sign ``user`` in through the login endpoint, which also starts the two-factor stage for an MFA user."""
    return client.post(reverse("login2"), {"email": user.email, "password": password}, format="json")


def session_request(client, user):
    """A request for ``user`` that carries the session that ``client`` holds."""
    request = RequestFactory().get("/")
    request.user = user
    request.session = client.session
    return request


def reauthenticate_with_password(client, password=TEST_PASSWORD):
    """Confirm the signed-in user's password through the reauthentication endpoint."""
    response = client.post(reverse("reauthenticate"), {"password": password}, format="json")
    assert response.status_code == HTTPStatus.OK, response_body(response)


def reauthenticate_with_second_factor(client, code):
    """Confirm the signed-in user's second factor with ``code`` through the two-factor reauthentication endpoint."""
    response = client.post(reverse("mfa_reauthenticate"), {"code": code}, format="json")
    assert response.status_code == HTTPStatus.OK, response_body(response)


@pytest.fixture
def encrypted_mfa_secrets(monkeypatch):
    """Make VUEDA's MFA adapter store secrets reversed, so code that skips ``decrypt`` reads the wrong secret."""
    from vueda.user.adapters import VuedaAllAuthMFAAdapter

    monkeypatch.setattr(VuedaAllAuthMFAAdapter, "encrypt", lambda self, text: text[::-1])
    monkeypatch.setattr(VuedaAllAuthMFAAdapter, "decrypt", lambda self, encrypted_text: encrypted_text[::-1])


def cached_filterset_field_names(filterset_class):
    """
    The names of the filters on ``filterset_class`` itself that are holding a built form field.

    ``django_filters.Filter.field`` caches the form field it builds on whichever filter it is read
    from, and a filterset's own ``base_filters`` are shared by every request the process handles.
    Value-derived filters (``AllValuesFilter`` and ``AllValuesMultipleFilter``) read their choices
    out of the database while building that field, so a field cached there freezes those choices for
    the life of the process: values added afterwards are rejected as invalid choices, and model-info
    reports the stale set.

    Read filters from a filterset instance, whose ``filters`` are per-request copies, rather than
    from the ``get_filters()`` classmethod, and this stays empty.
    """
    return sorted(name for name, filter_obj in filterset_class.base_filters.items() if "_field" in filter_obj.__dict__)


def clear_cached_filterset_fields(filterset_class):
    """
    Drop any form field cached on ``filterset_class``'s own filters, so a test starts from the state
    a fresh process would be in rather than from whatever earlier tests left behind. See
    ``cached_filterset_field_names`` for why those filters are shared.
    """
    for filter_obj in filterset_class.base_filters.values():
        filter_obj.__dict__.pop("_field", None)


def use_plain_base_manager(model, monkeypatch):
    """
    Stand Django's own fallback base manager in front of ``model`` for the duration of one test.

    This is what ``Model._base_manager`` is on a model that selected none: a plain
    ``models.Manager``, auto-created, named "_base_manager". Everything that reads a base manager
    reads ``_meta.base_manager`` — ``FormattedNameBaseModel._check_ordering`` and
    ``Collector.related_objects`` both — so replacing the cached value there exercises the same path
    a missing ``Meta.base_manager_name`` produces.

    Patched rather than declared because a fixture model whose real base manager couldn't resolve its
    own ``Meta.ordering`` would report ``vueda_core.E017`` for every ``manage.py check`` the project
    runs.
    """
    plain = models.Manager()
    plain.name = "_base_manager"
    plain.model = model
    plain.auto_created = True

    monkeypatch.setitem(model._meta.__dict__, "base_manager", plain)


def use_plain_default_manager(model, monkeypatch):
    """
    Stand a plain ``models.Manager`` in front of ``model`` as its default manager for the duration of
    one test, in place of whichever manager (typically ``FormattedNameManager``) it actually declares.

    ``Model._default_manager`` reads ``_meta.default_manager``, a ``cached_property``, so replacing
    the cached value here is what a caller reading ``model._default_manager`` sees — including
    ``build_prefetch_plan``, which builds a to-many expand's ``Prefetch`` queryset from exactly that
    manager. A model whose own default manager already prepares ``formatted_name`` (annotates a
    lookup expression, applies ``formatted_name_select_related``, or both) would make every queryset
    built from it look prepared whether or not the code under test did anything -- this is how a test
    starts from a queryset that manager has not already prepared, so a missing call downstream still
    shows up as unprepared rather than being masked by the manager.

    Patched rather than declared because a fixture model whose real default manager did not prepare
    ``formatted_name`` would carry that gap into every other test that touches it, rather than only
    the one that wants it.
    """
    plain = models.Manager()
    plain.name = "_default_manager"
    plain.model = model
    plain.auto_created = True

    monkeypatch.setitem(model._meta.__dict__, "default_manager", plain)


pytest_plugins = ["celery.contrib.pytest"]

# Avoid truncating the test database between after each transactional tests, we'll handle it ourselves in
# suffix_each_test.
TransactionTestCase._fixture_teardown = lambda self: None


@pytest.fixture(autouse=True, scope="session")
def import_instead_of_copying():
    """Make ``makevuedamigrations`` write migrations that import VUEDA's functions instead of copying them in.

    The coverage report then counts the code that those migrations run. The setting lasts until the test run ends.
    A test that needs copied functions sets ``_import_instead`` back to ``False`` with ``monkeypatch``.
    """
    MakeVuedaMigrationsCommand._import_instead = True


@pytest.fixture
def api_client():
    """
    Reuse the Django REST Framework API client for all tests intelligently (xdist will make a new one for each worker).
    """
    return APIClient()


@pytest.fixture
def production_error_bodies(settings):
    """
    Turn off ``DEBUG`` and ``IN_TESTS``, so an error body's ``serverStack`` holds only the exception line.

    With either setting on, ``serverStack`` holds the full traceback, which differs between two code
    paths that raise the same exception. A test that compares two error bodies uses this fixture.
    """
    settings.DEBUG = False
    settings.IN_TESTS = False


def resolve_permissions(names):
    """
    Return the ``Permission`` row for each name in ``names``, in the order of ``names``.

    Each name has the form that ``has_perm`` reads, ``<app_label>.<codename>``, such as
    ``store.update_customer``. Raises ``ValueError`` for a name that is not in that form. Raises
    ``Permission.DoesNotExist`` with a message that lists every name that matches no row, so a
    misspelled name fails the test instead of passing as a denial.
    """
    pairs = []
    for name in names:
        app_label, dot, codename = name.partition(".")
        if not dot or not app_label or not codename:
            raise ValueError(f"Permission name {name!r} is not in the form <app_label>.<codename>.")
        pairs.append((app_label, codename))
    if not pairs:
        return []

    query = Q()
    for app_label, codename in pairs:
        query |= Q(content_type__app_label=app_label, codename=codename)
    found = {
        (permission.content_type.app_label, permission.codename): permission
        for permission in Permission.objects.filter(query).select_related("content_type")
    }

    missing = [f"{app_label}.{codename}" for app_label, codename in pairs if (app_label, codename) not in found]
    if missing:
        raise Permission.DoesNotExist(f"No permission named {', '.join(missing)}.")
    return [found[pair] for pair in pairs]


@pytest.fixture
def user_with_permissions(db):
    """
    Return a function that creates an active user who holds only the named permissions.

    The function takes permission names in the form ``<app_label>.<codename>``, such as
    ``store.update_customer``. It raises ``ValueError`` for a name that is not in that form. It
    raises ``Permission.DoesNotExist`` for a name that matches no permission. The optional
    ``groups`` argument takes the names of existing groups to add the user to. The user then also
    holds the permissions of those groups. Each call creates a new user with a unique
    ``domain.invalid`` email address, whose password is ``TEST_PASSWORD``.

    The function grants every permission before it returns the user. Django caches a user's
    permissions on the user object at the first ``has_perm`` call, so a grant after that call
    would not reach the cached object.
    """
    created = 0

    def create(*permission_names, groups=(), name="Test user"):
        nonlocal created
        permissions = resolve_permissions(permission_names)
        created += 1
        user = get_user_model().objects.create_user(
            email=f"user-{created}@domain.invalid",
            password=TEST_PASSWORD,
            name=name,
            is_active=True,
        )
        user.user_permissions.set(permissions)
        for group_name in groups:
            user.groups.add(Group.objects.get(name=group_name))
        return user

    return create


@pytest.fixture
def client_with_permissions(user_with_permissions):
    """
    Return a function that creates a user who holds only the named permissions and returns an API client.

    The function takes permission names in the form ``<app_label>.<codename>``, such as
    ``store.update_customer``. It also takes the optional ``groups`` argument, which takes the names
    of existing groups to add the user to, and the optional ``name`` argument, which sets the user's
    name. The user also holds the permissions of any groups that ``groups`` names. The function
    creates that user and returns a new ``APIClient`` that is authenticated as the user. A test that
    also needs the user object can call ``user_with_permissions`` and then
    ``api_client.force_authenticate(user)``.
    """

    def create(*permission_names, **kwargs):
        client = APIClient()
        client.force_authenticate(user_with_permissions(*permission_names, **kwargs))
        return client

    return create


@pytest.fixture(autouse=True, scope="function")
def clear_cache():
    """Empty the cache before each test, so rate-limit counts and cooldowns from one test never reach another."""
    cache.clear()


@pytest.fixture(autouse=True, scope="function")
def close_db_logging_connection():
    """Close the ``db_logging`` connection after each test, so a test that did not declare it never inherits it open.

    A test that lists ``db_logging`` in its ``databases`` opens that connection, and nothing else closes it before a
    synchronous, non-transactional test. ``suffix_each_test`` closes connections only for transactional and
    asynchronous tests. A later test that changes ``INSTALLED_APPS`` reloads the app registry, and
    ``django.contrib.postgres`` then registers its type handlers on every open connection. That queries ``db_logging``
    whenever its cached type ids were cleared, which a migration with a ``CreateExtension`` operation does. A test that
    did not declare ``db_logging`` then fails with ``DatabaseOperationForbidden``.
    """
    yield

    db.connections["db_logging"].close()


@pytest.fixture(autouse=True, scope="function")
def discard_orphaned_event_models():
    """Drop event models that history registered for a model ``isolate_apps`` has since rolled back.

    ``pghistory.track`` attaches the event model it generates to the tracked model's app ``models``
    module and registers its triggers in the process-wide ``pgtrigger`` registry. ``isolate_apps``
    restores the app registry when its block exits, but restores neither of those, so the generated
    class and its trigger names outlive the model they track. A later test that reuses the model
    name then fails, because pghistory refuses to overwrite an existing module attribute and
    pgtrigger refuses a duplicate trigger name on a table.

    Removing only the orphans keeps both protections intact for a real name collision.
    """
    yield

    from django.apps import apps
    from pgtrigger import registry as pgtrigger_registry

    def is_orphaned(model):
        app_models = apps.all_models.get(model._meta.app_label, {})
        return app_models.get(model._meta.model_name) is not model

    for app_config in apps.get_app_configs():
        models_module = getattr(app_config, "models_module", None)
        if models_module is None:
            continue
        registered = apps.all_models[app_config.label]
        for name, value in list(vars(models_module).items()):
            if not isinstance(value, type) or getattr(value, "pgh_tracked_model", None) is None:
                continue
            if registered.get(name.lower()) is not value:
                delattr(models_module, name)

    for uri, (model, _trigger) in list(pgtrigger_registry._registry.items()):
        if is_orphaned(model):
            pgtrigger_registry.delete(uri)


def drop_test_database(db_name):
    """Drop the database named ``db_name``, closing any connections that are still open to it."""
    conn = connect(settings.TEST_POSTGRES_DB)
    try:
        conn.autocommit = True
        cur = conn.cursor()
        sql_str = sql.SQL("DROP DATABASE {} with (force);").format(sql.Identifier(db_name))
        cur.execute(sql_str)
        cur.close()
    finally:
        if conn is not None:
            conn.close()


@pytest.fixture(scope="session")
def test_database_user(django_db_blocker):
    """
    Return the name of the PostgreSQL user that the tests connect as.

    The name comes from the server, not from the ``USER`` setting. ``USER`` is empty when ``DATABASE_URL`` names no
    user, for example ``postgresql:///vueda`` with peer authentication.
    """
    with django_db_blocker.unblock():
        # The no-database cursor connects to the maintenance database, so it leaves no connection open to the test
        # database, which suffix_each_test copies.
        with db.connections["default"]._nodb_cursor() as cursor:
            cursor.execute("SELECT current_user;")
            return cursor.fetchone()[0]


@pytest.fixture(scope="session")
def lean_template_database(django_db_setup, django_db_blocker):
    """
    Build a template database that has the migrations of every app applied except the test apps', and return its name.

    A test marked ``lean_database`` gets a copy of this template from ``suffix_each_test`` instead of a copy of the
    full test database. Running ``migrate`` costs more the more migrations are already applied, because Django replays
    the model state of every applied migration. The test apps' migrations hold most of the suite's models, so a test
    that runs ``migrate`` itself is much faster here. For example, reversing ``vueda_vdq`` to ``0001`` against the full
    test database replays every test app's migrations first, because their app labels sort before ``vueda_vdq``.

    The test apps stay installed. Their migrations are only left unapplied, so their tables do not exist in this
    database. The app that holds ``AUTH_USER_MODEL`` is migrated anyway, because VUEDA's own migrations depend on it.

    The template is built the first time a marked test asks for it, once per xdist worker, and dropped when the session
    ends. A template that an earlier run left behind is dropped and built again. A run leaves one behind when it is
    killed before the session ends. A template whose ``migrate`` fails part-way is dropped straight away.
    """
    default = settings.DATABASES["default"]
    full_name = default["NAME"]
    lean_name = f"{full_name}_lean"
    user_app_label = get_user_model()._meta.app_label
    unmigrated_test_apps = {
        app_config.label: None
        for app_config in apps.get_app_configs()
        if app_config.name.startswith("tests.") and app_config.label != user_app_label
    }

    with django_db_blocker.unblock():
        db.connections.close_all()
        connection = db.connections["default"]
        # Create it through Django's own connection, the way Django creates the test database, so it is owned by the
        # same user that runs the migrations.
        with connection._nodb_cursor() as cursor:
            quoted_lean_name = connection.ops.quote_name(lean_name)
            cursor.execute(f"DROP DATABASE IF EXISTS {quoted_lean_name} WITH (FORCE);")
            cursor.execute(f"CREATE DATABASE {quoted_lean_name};")
        default["NAME"] = lean_name
        migrated = False
        try:
            with pytest.MonkeyPatch.context() as monkeypatch:
                # An app whose migration module is None is treated as having no migrations, so migrate skips it.
                monkeypatch.setattr(
                    settings, "MIGRATION_MODULES", {**settings.MIGRATION_MODULES, **unmigrated_test_apps}
                )
                call_command("migrate", verbosity=0)
            migrated = True
        finally:
            # PostgreSQL only copies a template that has no open connections.
            db.connections.close_all()
            default["NAME"] = full_name
            if not migrated:
                drop_test_database(lean_name)

    yield lean_name

    with django_db_blocker.unblock():
        drop_test_database(lean_name)


@pytest.fixture(autouse=True, scope="function")
def suffix_each_test(request):
    """
    A `pytest` fixture to isolate the database state for each asynchronous Django test when using `pytest-django` with
    `pytest-xdist`, specifically for PostgreSQL.

    This fixture is automatically applied to each test function. It is designed to operate with Django's test framework
    in a `pytest` environment. It explicitly targets asynchronous test functions or transactional tests. It generates a
    unique db name to the base database name provided by `pytest-django`. This unique name ensures that each test is
    executed in database isolation, which makes parallel test execution using `pytest-xdist` more sane.

    The fixture takes care of both setting up and tearing down these individual test databases. It dynamically creates
    a new database for the test and drops it afterward. This is managed using PostgreSQL commands, with a consideration
    for the PostgreSQL limit of 63 characters on database names.

    The new database is a copy of the full test database. A test that is also marked ``lean_database`` gets a copy of
    the lean template database instead. See ``lean_template_database`` for what that template leaves out.

    Database connections are closed after each test to maintain a clean state.

    You must configure your Django settings to use the 'TEST_POSTGRES_DB' setting for the PostgreSQL server connection.
    """

    marker = request.node.get_closest_marker("django_db")
    is_transactional = marker.kwargs.get("transaction", False) if marker else False
    is_lean = request.node.get_closest_marker("lean_database") is not None

    if is_lean and not is_transactional:
        pytest.fail(
            "A test marked lean_database must also be marked django_db(transaction=True). Only a transactional test "
            "gets its own copy of a template database. Any other test runs inside the full test database.",
            pytrace=False,
        )

    if not asyncio.iscoroutinefunction(request.function) and not is_transactional:
        # Skip synchronous tests
        return

    db.connections.close_all()

    template_name = settings.DATABASES.get("default").get("NAME")
    source_name = request.getfixturevalue("lean_template_database") if is_lean else template_name
    owner = request.getfixturevalue("test_database_user")
    suffix = hashlib.sha1(request.function.__name__.encode("utf-8")).hexdigest()
    db_name = f"{template_name}_{suffix}"
    # PostgreSQL has a limit of 63 characters on db names.
    if len(db_name) > POSTGRES_MAX_DB_NAME_LENGTH:
        db_name = db_name[:POSTGRES_MAX_DB_NAME_LENGTH]
    settings.DATABASES.get("default")["NAME"] = db_name

    def clean_up_db():
        from django import db

        db.connections.close_all()
        drop_test_database(db_name)

        settings.DATABASES.get("default")["NAME"] = template_name
        if is_lean:
            # The cached content types carry the lean database's ids, which name other models in the full database.
            ContentType.objects.clear_cache()

    conn = connect(settings.TEST_POSTGRES_DB)
    try:
        conn.autocommit = True
        cur = conn.cursor()
        # The copy is owned by the user that the tests connect as, not by the TEST_POSTGRES_DB user that creates it.
        # Since PostgreSQL 15 the public schema belongs to the database owner, so otherwise the tests could not create
        # tables in the copy, as a test that runs migrate does.
        sql_str = sql.SQL("CREATE DATABASE {} TEMPLATE {} OWNER {};").format(
            sql.Identifier(db_name),
            sql.Identifier(source_name),
            sql.Identifier(owner),
        )
        cur.execute(sql_str)
        cur.close()
        request.addfinalizer(clean_up_db)
        if is_lean:
            # The lean database gives content types other ids than the full database does, so the ids cached so far
            # name other models here.
            ContentType.objects.clear_cache()
    finally:
        if conn is not None:
            conn.close()


class BaseTestAssertResponseMixin:
    def assert_response(self, response, expected_status_code):
        if response.status_code != expected_status_code:
            try:
                my_json = response.json()
                if "serverStack" in my_json:
                    print(
                        f"Unexpected response code: {response.status_code} != {expected_status_code}\n"
                        f"server stack:\n{my_json['serverStack']}"
                    )
                else:
                    print(
                        f"Unexpected response code: {response.status_code} != {expected_status_code}\n"
                        f"response was:\n{response_body(response)}"
                    )
            except ValueError:
                print(
                    f"Unexpected response code: {response.status_code} != {expected_status_code}\nresponse was:\n"
                    f"{response_body(response)}"
                )
        assert response.status_code == expected_status_code, response_body(response)


class BaseTestGroupMixin:
    groups_to_create: ClassVar[dict]

    @property
    def groups(self):
        """
        Create the groups in ``groups_to_create`` and give them their permissions.

        The content types and permissions for every group are each fetched in a single query, rather
        than a pair of queries per permission entry. Almost every test builds groups during setup and
        some name a hundred permissions, so those per-entry lookups were a large share of the setup
        cost. ``ContentType.objects.get()`` does not use the content type cache, so none of them were
        being saved by it either.
        """
        if hasattr(self, "_groups"):
            return self._groups

        wanted_content_types = {
            (app_label, model.lower())
            for permissions in self.groups_to_create.values()
            for app_label, model, _perm_name in permissions
        }

        content_types = {}
        if wanted_content_types:
            query = Q()
            for app_label, model_name in wanted_content_types:
                query |= Q(app_label=app_label, model=model_name)
            content_types = {
                (content_type.app_label, content_type.model): content_type
                for content_type in ContentType.objects.filter(query)
            }

            missing = wanted_content_types - set(content_types)
            if missing:
                names = ", ".join(f"{app_label}.{model}" for app_label, model in sorted(missing))
                raise ContentType.DoesNotExist(f"No content type for {names}.")

        # Permissions for a model are few, so fetching all of them for the content types in play is
        # cheaper than asking for each (content type, codename) pair individually.
        permissions_by_content_type_and_codename = {
            (permission.content_type_id, permission.codename): permission
            for permission in Permission.objects.filter(content_type__in=list(content_types.values()))
        }

        self._groups = []
        for group_name, permissions in self.groups_to_create.items():
            group, _ = Group.objects.get_or_create(name=group_name)
            group_permissions = []
            for app_label, model, perm_name in permissions:
                content_type = content_types[(app_label, model.lower())]
                # A content type's `model` is the model's `_meta.model_name`, which is its class name
                # lowercased, so it gives the same codename as resolving the model class would.
                codename = f"{perm_name}_{content_type.model}"
                permission = permissions_by_content_type_and_codename.get((content_type.pk, codename))
                if permission is None:
                    raise Permission.DoesNotExist(f"No permission with codename {codename!r} on {app_label}.{model}.")
                group_permissions.append(permission)
            group.permissions.set(group_permissions)
            self._groups.append(group)

        return self._groups


class BaseTestUserMixin:
    users_to_create: ClassVar[dict]

    @property
    def users(self):
        if not hasattr(self, "_users"):
            if hasattr(self, "groups_to_create"):
                # Ensure groups are created
                self.groups  # noqa
            self._users = {}
            for email, user_data in self.users_to_create.items():
                # "permissions" is optional. Its names take the form <app_label>.<codename>, which
                # resolve_permissions reads. The call runs before this user is created, so a misspelled
                # name fails the test before the user exists.
                permissions = resolve_permissions(user_data.get("permissions", ()))
                user, _ = get_user_model().objects.get_or_create(
                    email=email,
                    defaults={
                        "name": user_data["name"],
                        "is_active": True,
                        "is_superuser": user_data.get("is_superuser", False),
                    },
                )
                # "password" is optional: a test names one only when its exact value matters.
                user.set_password(user_data.get("password", TEST_PASSWORD))
                user.save()
                # "groups" is optional, for users that only exist to be associated with test objects.
                for group_name in user_data.get("groups", ()):
                    group = Group.objects.get(name=group_name)
                    user.groups.add(group)
                if permissions:
                    user.user_permissions.add(*permissions)
                self._users[email] = user
        return self._users


class BaseTestCommonModelViewSet(BaseTestAssertResponseMixin, BaseTestUserMixin, BaseTestGroupMixin):
    model: models.Model = None
    page_data_arguments = ()

    def list_url(self, query=None):
        return reverse(f"{self.model._meta.label_lower}-list", query=query)

    def detail_url(self, pk, query=None):
        return reverse(f"{self.model._meta.label_lower}-detail", kwargs={"pk": pk}, query=query)

    @pytest.fixture
    def page_data(self):
        for data in self.page_data_arguments:
            self.model.objects.create(**data)
        return self.model.objects.all()

    @staticmethod
    def convert_response(response):
        # the response.data nested serializers can be OrderedDicts or ReturnDict, since tests skip JSON serialization
        # we need to convert them to dicts
        return {k: dict(v) if isinstance(v, dict) else v for k, v in response.data.items()}


class BaseTestListModelViewSet:
    list_keys_arguments = set()

    @pytest.fixture
    def list_querystring(self):
        return {}

    # page_data is needed for object creation, even though it isn't used directly in test_list.
    def test_list(self, page_data, authenticated_client, list_querystring):
        keys = {"id", "object_revision", "formatted_name"}.union(self.list_keys_arguments)

        # Do we have a workflow?
        if hasattr(self.model, "workflow"):
            keys.update(
                {
                    "workflow_state_code": "draft",
                    "workflow_state_name": "Draft",
                }
            )

        response = authenticated_client.get(self.list_url(), data=list_querystring, format="json")
        assert response.status_code == HTTPStatus.OK, response_body(response)
        # Find the record being validated by matching its values rather than assuming it is first in
        # the results, because other rows can sort before it.
        response_info = response.json()
        index_of_page_data_arguments_item = None
        for index, result in enumerate(response_info["results"]):
            if index_of_page_data_arguments_item is not None:
                break
            if not self.page_data_arguments:
                index_of_page_data_arguments_item = 0
            else:
                all_match = set()
                for key, value in self.page_data_arguments[0].items():
                    # Make sure iterables are the same type.
                    if isinstance(value, Iterable) and not isinstance(value, str):
                        value = tuple(value)
                    if isinstance(result[key], Iterable) and not isinstance(result[key], str):
                        result[key] = tuple(result[key])
                    all_match.add(result[key] == value)
                if all(all_match):
                    index_of_page_data_arguments_item = index

        # If the index is still none, then we need the results to figure out why.
        assert index_of_page_data_arguments_item is not None, response_info["results"]

        object_revision = response_info["results"][index_of_page_data_arguments_item]["object_revision"]
        assert object_revision is not None
        assert keys == set(response_info["results"][index_of_page_data_arguments_item].keys())
        assert {x["id"] for x in response_info["results"]} == set(list_querystring["id"])


class BaseTestDetailModelViewSet:
    @pytest.fixture
    def detail_querystring(self):
        return {}


class BaseTestCreateModelViewSet:
    expected_create_status_code = HTTPStatus.CREATED

    @pytest.fixture
    def create_arguments(self):
        raise NotImplementedError

    @pytest.fixture
    def expected_create_response(self, create_arguments):
        return dict(create_arguments)

    def update_expected_create_response(self, expected_create_response, new_instance):
        expected_create_response.update(
            {
                "object_revision": object_revision_of(new_instance),
                "id": new_instance.id,
            }
        )

        # Do we have a workflow?
        if hasattr(new_instance, "workflow") and "workflow_state_code" not in expected_create_response:
            expected_create_response.update(
                {
                    "workflow_state_code": "draft",
                    "workflow_state_name": "Draft",
                }
            )

    # page_data is needed for object creation, even though it isn't used directly in test_list.
    def test_create(
        self, page_data, authenticated_client, create_arguments, expected_create_response, detail_querystring
    ):
        status_code = self.expected_create_status_code
        response = authenticated_client.post(self.list_url(detail_querystring), data=create_arguments, format="json")
        new_instance = self.model.objects.latest("pk")
        assert response.status_code == status_code, response_body(response)
        assert new_instance is not None
        self.update_expected_create_response(expected_create_response, new_instance)
        if status_code == HTTPStatus.CREATED:
            assert self.convert_response(response) == expected_create_response


class BaseTestRetrieveModelViewSet:
    @pytest.fixture
    def expected_retrieve_response(self, page_data):
        raise NotImplementedError

    def update_expected_retrieve_response(self, expected_retrieve_response, instance):
        # Do we have a workflow?
        if hasattr(instance, "workflow") and "workflow_state_code" not in expected_retrieve_response:
            expected_retrieve_response.update(
                {
                    "workflow_state_code": "draft",
                    "workflow_state_name": "Draft",
                }
            )

    def test_retrieve(self, page_data, authenticated_client, expected_retrieve_response, detail_querystring):
        instance = page_data.first()
        response = authenticated_client.get(self.detail_url(instance.id), data=detail_querystring)
        self.update_expected_retrieve_response(expected_retrieve_response, instance)
        assert response.status_code == HTTPStatus.OK, response_body(response)
        assert response.data == expected_retrieve_response


class BaseTestDestroyModelViewSet:
    def test_destroy(self, page_data, authenticated_client):
        pk = page_data.first().id
        response = authenticated_client.delete(self.detail_url(pk))
        if self.has_delete_permission:
            assert response.status_code == HTTPStatus.NO_CONTENT, response_body(response)
            assert not self.model.objects.filter(pk=pk).exists()
        else:
            assert response.status_code == HTTPStatus.FORBIDDEN, response_body(response)
            assert self.model.objects.filter(pk=pk).exists()


class BaseTestUpdateModelViewSet:
    expected_update_status_code = HTTPStatus.OK

    @pytest.fixture
    def update_arguments(self, page_data):
        raise NotImplementedError

    @pytest.fixture
    def expected_update_response(self, update_arguments):
        return dict(update_arguments)

    @pytest.fixture
    def authenticated_client(self, api_client):
        raise NotImplementedError

    def update_expected_update_response(self, expected_update_response, updated_instance):
        expected_update_response["object_revision"] = object_revision_of(updated_instance)

        # Do we have a workflow?
        if hasattr(updated_instance, "workflow") and "workflow_state_code" not in expected_update_response:
            expected_update_response.update(
                {
                    "workflow_state_code": "draft",
                    "workflow_state_name": "Draft",
                }
            )

    def test_update(
        self,
        page_data,
        authenticated_client,
        update_arguments,
        expected_update_response,
        detail_querystring,
    ):
        status_code = self.expected_update_status_code
        response = authenticated_client.put(
            self.detail_url(page_data.first().id, detail_querystring), data=update_arguments, format="json"
        )
        updated_instance = self.model.objects.first()
        assert response.status_code == status_code, response_body(response)
        assert updated_instance is not None
        self.update_expected_update_response(expected_update_response, updated_instance)
        if status_code == HTTPStatus.OK:
            assert self.convert_response(response) == expected_update_response


class BaseTestModelViewSet(
    BaseTestListModelViewSet,
    BaseTestDetailModelViewSet,
    BaseTestCreateModelViewSet,
    BaseTestRetrieveModelViewSet,
    BaseTestDestroyModelViewSet,
    BaseTestUpdateModelViewSet,
    BaseTestCommonModelViewSet,
):
    has_delete_permission = False


class BaseTestCallCommand:
    def call_command_capturing_output(self, *args, stdout=None, stderr=None):
        """
        Call a management command and capture the results.

        Args:
            *args: All arguments are passed to call command.

        Returns:
            tuple:
                boolean: False if erred calling the command, True otherwise.
                string: The captured results or error text.
        """
        err = io.StringIO() if stderr is None else stderr
        out = io.StringIO() if stdout is None else stdout

        # If we don't do this, sometimes we can't import a newly created migration.
        # Do it here, so we don't need to know which calls require it, and which don't.
        importlib.invalidate_caches()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            call_command(*args)

        # Did an error occur?
        if err.tell():
            err.seek(0)
            return False, err.read()

        # Return the results.
        out.seek(0)
        return True, out.readlines()
