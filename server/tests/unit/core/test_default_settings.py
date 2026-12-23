import sqlite3
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.db.backends.postgresql.psycopg_any import IsolationLevel
from django.db.backends.sqlite3.base import DatabaseWrapper

from vueda.core.config import TomlEnv
from vueda.core.config import load_toml
from vueda.core.default_settings import get_defaults


ROOT_DIR = Path(__file__).resolve(strict=True).parent.parent.parent.parent


def _env(**environ_overrides):
    config = {**load_toml(ROOT_DIR / "config.toml"), **load_toml(ROOT_DIR / "config.local.toml")}
    return TomlEnv(config, environ=environ_overrides)


def test_email_backend_is_used_by_default():
    # use_mailers defaults to False, so the EMAIL_BACKEND/EMAIL_TIMEOUT configuration is returned.
    defaults = get_defaults(_env())

    assert defaults["EMAIL_BACKEND"] == "django.core.mail.backends.console.EmailBackend"
    assert defaults["EMAIL_TIMEOUT"] == 5  # noqa: PLR2004
    assert "MAILERS" not in defaults


def test_use_mailers_configures_mailers():
    defaults = get_defaults(_env(), use_mailers=True)

    assert defaults["MAILERS"] == {
        "default": {
            "BACKEND": "django.core.mail.backends.console.EmailBackend",
            "OPTIONS": {"timeout": 5},
        }
    }
    assert "EMAIL_BACKEND" not in defaults
    assert "EMAIL_TIMEOUT" not in defaults


def test_use_mailers_respects_email_backend_override():
    env = _env(
        EMAIL_BACKEND="anymail.backends.mailgun.EmailBackend",
        ANYMAIL_MAILGUN_API_KEY="key",
        ANYMAIL_MAILGUN_SENDER_DOMAIN="domain.invalid",
        ANYMAIL_MAILGUN_WEBHOOK_SIGNING_KEY="signing-key",
    )

    defaults = get_defaults(env, use_mailers=True)

    assert defaults["MAILERS"]["default"]["BACKEND"] == "anymail.backends.mailgun.EmailBackend"
    assert defaults["ANYMAIL_MAILGUN_API_KEY"] == "key"


def test_mailgun_backend_sets_the_anymail_webhook_secret():
    env = _env(
        EMAIL_BACKEND="anymail.backends.mailgun.EmailBackend",
        ANYMAIL_MAILGUN_API_KEY="key",
        ANYMAIL_MAILGUN_SENDER_DOMAIN="domain.invalid",
        ANYMAIL_MAILGUN_WEBHOOK_SIGNING_KEY="signing-key",
        ANYMAIL_WEBHOOK_SECRET="user:pass",
    )

    defaults = get_defaults(env)

    # Anymail reads the basic-auth secret from ANYMAIL_WEBHOOK_SECRET or ANYMAIL["WEBHOOK_SECRET"].
    assert defaults["ANYMAIL_WEBHOOK_SECRET"] == "user:pass"
    assert "WEBHOOK_SECRET" not in defaults


def test_isolation_level_is_set_for_postgres():
    defaults = get_defaults(_env(DATABASE_URL="postgres://vueda@localhost:5432/vueda"))

    assert defaults["DATABASES"]["default"]["ENGINE"] == "django.db.backends.postgresql"
    assert defaults["DATABASES"]["default"]["OPTIONS"]["isolation_level"] == IsolationLevel.REPEATABLE_READ


def test_isolation_level_is_omitted_for_sqlite():
    # isolation_level is a psycopg enum; sqlite3.connect rejects it with
    # "isolation_level must be str or None", which broke every management command run against
    # the sqlite settings used for documentation builds.
    defaults = get_defaults(_env(DATABASE_URL="sqlite:///db.sqlite3"))

    assert defaults["DATABASES"]["default"]["ENGINE"] == "django.db.backends.sqlite3"
    assert "isolation_level" not in defaults["DATABASES"]["default"]["OPTIONS"]


def test_sqlite_connection_params_are_accepted_by_the_driver(tmp_path):
    defaults = get_defaults(_env(DATABASE_URL=f"sqlite:///{tmp_path / 'db.sqlite3'}"))

    connection = DatabaseWrapper({**defaults["DATABASES"]["default"], "TIME_ZONE": None})
    sqlite3.connect(**connection.get_connection_params()).close()


def test_spectacular_tags_omit_workflow_when_workflow_app_is_omitted():
    defaults = get_defaults(
        _env(
            VUEDA_APPS="vueda.core,vueda.history,vueda.info,vueda.user,vueda.release",
        )
    )

    if "SPECTACULAR_SETTINGS" not in defaults:
        pytest.skip("drf-spectacular is not installed")

    tag_names = {tag["name"] for tag in defaults["SPECTACULAR_SETTINGS"]["TAGS"]}

    assert "vueda.info" in tag_names
    assert "vueda.user" in tag_names
    assert "vueda.workflow" not in tag_names


def test_the_schema_view_requires_list_permission_by_default():
    defaults = get_defaults(_env())

    if "SPECTACULAR_SETTINGS" not in defaults:
        pytest.skip("drf-spectacular is not installed")

    assert defaults["SPECTACULAR_SETTINGS"]["SERVE_PERMISSIONS"] == ["vueda.core.permissions.HasListPermission"]


def test_the_history_backend_is_configured_for_every_project():
    defaults = get_defaults(_env())

    assert "pghistory" in defaults["THIRD_PARTY_APPS"]
    assert "pgtrigger" in defaults["THIRD_PARTY_APPS"]
    assert defaults["PGHISTORY_APPEND_ONLY"] is True
    assert defaults["PGHISTORY_CREATED_AT_FUNCTION"] == "clock_timestamp()"

    middleware = defaults["MIDDLEWARE"]

    assert (
        middleware.index("vueda.history.middleware.VuedaHistoryMiddleware")
        == middleware.index("django.contrib.auth.middleware.AuthenticationMiddleware") + 1
    )


def test_omitting_the_history_app_is_rejected():
    # The event models VUEDA ships live in the migrations of each app that owns a tracked model,
    # and those migrations depend on the pghistory app, so the configuration cannot load its
    # migration graph without it.
    with pytest.raises(ImproperlyConfigured, match=r"'vueda\.history' is required"):
        get_defaults(_env(VUEDA_APPS="vueda.core,vueda.info,vueda.user,vueda.release"))


def test_cache_url_configures_the_default_cache():
    # The URL carries the backend, the location, and the key prefix that separates two deployments
    # sharing one instance, so no separate setting has to agree with it.
    defaults = get_defaults(_env(CACHE_URL="redis://cache.invalid:6379/2?key_prefix=widgets-"))

    assert defaults["CACHES"] == {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": "redis://cache.invalid:6379/2",
            "KEY_PREFIX": "widgets-",
        }
    }
    assert defaults["SESSION_ENGINE"] == "django.contrib.sessions.backends.cache"


def test_cache_url_selects_the_backend_by_scheme():
    # A deployment that cannot run a second service picks the database cache through the same key.
    defaults = get_defaults(_env(CACHE_URL="db://vueda_cache"))

    assert defaults["CACHES"] == {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "vueda_cache",
        }
    }


def test_omitting_the_cache_url_is_rejected():
    # Sessions live in this cache. Without the key, Django's own default would be a per-process
    # LocMemCache, which divides sessions across worker processes instead of failing.
    config = {**load_toml(ROOT_DIR / "config.toml"), **load_toml(ROOT_DIR / "config.local.toml")}
    del config["CACHE_URL"]

    with pytest.raises(KeyError, match="CACHE_URL"):
        get_defaults(TomlEnv(config, environ={}))


def test_no_reply_email_is_read_from_config():
    assert get_defaults(_env())["NO_REPLY_EMAIL"] == "no-reply@domain.invalid"


def test_omitting_the_no_reply_email_is_rejected():
    # The user app sends account email from this address, so a project without it would fail only
    # when the first password reset or welcome email is sent.
    config = {**load_toml(ROOT_DIR / "config.toml"), **load_toml(ROOT_DIR / "config.local.toml")}
    del config["NO_REPLY_EMAIL"]

    with pytest.raises(KeyError, match="NO_REPLY_EMAIL"):
        get_defaults(TomlEnv(config, environ={}))


def test_account_reauthentication_timeout_reads_the_environment_as_an_integer():
    # allauth compares the timeout with elapsed seconds, so a string from the environment would raise.
    defaults = get_defaults(_env(ACCOUNT_REAUTHENTICATION_TIMEOUT="60"))

    assert defaults["ACCOUNT_REAUTHENTICATION_TIMEOUT"] == 60  # noqa PLR2004


def test_account_reauthentication_timeout_defaults_to_five_minutes():
    defaults = get_defaults(_env())

    assert defaults["ACCOUNT_REAUTHENTICATION_TIMEOUT"] == 300  # noqa PLR2004


STREAMS_BASE_APPS = "vueda.core,vueda.history,vueda.info,vueda.user,vueda.release,vueda.streams"


def test_streams_adds_the_object_streams_app():
    defaults = get_defaults(_env(VUEDA_APPS=STREAMS_BASE_APPS))

    assert "object_streams" in defaults["THIRD_PARTY_APPS"]
    assert "vueda.workflow.streams" not in defaults["VUEDA_APPS"]


def test_streams_with_workflow_adds_workflow_capture():
    defaults = get_defaults(_env(VUEDA_APPS=f"{STREAMS_BASE_APPS},vueda.workflow"))

    assert "vueda.workflow.streams" in defaults["VUEDA_APPS"]


def test_workflow_without_streams_adds_no_stream_apps():
    defaults = get_defaults(_env(VUEDA_APPS="vueda.core,vueda.history,vueda.info,vueda.user,vueda.workflow"))

    assert "object_streams" not in defaults["THIRD_PARTY_APPS"]
    assert "vueda.workflow.streams" not in defaults["VUEDA_APPS"]


def test_use_streams_adds_streams_to_the_default_apps():
    defaults = get_defaults(_env(), use_streams=True)
    default_apps = get_defaults(_env())["VUEDA_APPS"]

    assert defaults["VUEDA_APPS"] == [*default_apps, "vueda.streams", "vueda.workflow.streams"]
    assert "object_streams" in defaults["THIRD_PARTY_APPS"]
    assert "vueda.streams" in defaults["INSTALLED_APPS"]


def test_use_streams_does_not_duplicate_a_listed_streams_app():
    defaults = get_defaults(_env(VUEDA_APPS=STREAMS_BASE_APPS), use_streams=True)

    assert defaults["VUEDA_APPS"].count("vueda.streams") == 1


def test_streams_does_not_duplicate_listed_stream_apps():
    defaults = get_defaults(
        _env(
            VUEDA_APPS=f"{STREAMS_BASE_APPS},vueda.workflow,vueda.workflow.streams",
            THIRD_PARTY_APPS="rest_framework,object_streams",
        )
    )

    assert defaults["THIRD_PARTY_APPS"].count("object_streams") == 1
    assert defaults["VUEDA_APPS"].count("vueda.workflow.streams") == 1
    assert len(defaults["INSTALLED_APPS"]) == len(set(defaults["INSTALLED_APPS"]))


def test_the_password_validators_include_every_validator_that_django_ships():
    validators = get_defaults(_env())["AUTH_PASSWORD_VALIDATORS"]

    assert [validator["NAME"] for validator in validators] == [
        "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "django.contrib.auth.password_validation.MinimumLengthValidator",
        "django.contrib.auth.password_validation.CommonPasswordValidator",
        "django.contrib.auth.password_validation.NumericPasswordValidator",
        "pwned_passwords_django.validators.PwnedPasswordsValidator",
    ]
    # VUEDA's user model has one name field, which Django's default attributes leave out.
    assert validators[0]["OPTIONS"] == {"user_attributes": ("email", "name")}
