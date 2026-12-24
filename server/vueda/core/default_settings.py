"""Default Django settings factory for VUEDA applications."""

from __future__ import annotations


__all__ = (
    "EnvLike",
    "get_defaults",
    "get_production_defaults",
)

import logging
import os
from collections.abc import Callable
from typing import Any
from typing import Protocol
from typing import TypeVar

from django.core.exceptions import ImproperlyConfigured
from django.db.backends.postgresql.psycopg_any import IsolationLevel
from pghistory import config as pghistory_config


_T = TypeVar("_T")

# ``isolation_level`` is a psycopg enum, so it is only meaningful for the postgres family of
# backends. Other backends either ignore it or reject it outright; sqlite raises
# ``TypeError: isolation_level must be str or None`` on connect.
_POSTGRES_ENGINES = frozenset(
    {
        "django.db.backends.postgresql",
        "django.contrib.gis.db.backends.postgis",
        "timescale.db.backends.postgresql",
        "timescale.db.backends.postgis",
    }
)


class EnvLike(Protocol):  # pragma: no cover
    def __call__(self, key: str, default: Any = ...) -> Any: ...
    def bool(self, key: str, default: Any = ...) -> bool: ...
    def str(self, key: str, default: Any = ...) -> str: ...
    def int(self, key: str, default: Any = ...) -> int: ...
    def float(self, key: str, default: Any = ...) -> float: ...
    def decimal(self, key: str, default: Any = ...) -> Any: ...
    def dict(
        self,
        key: str,
        default: Any = ...,
        *,
        delimiter: str = ...,
        key_value_delimiter: str = ...,
        subcast_keys: Callable[[Any], Any] | None = ...,
        subcast_key: Callable[[Any], Any] | None = ...,
        subcast_values: Callable[[Any], Any] | None = ...,
    ) -> dict[Any, Any]: ...
    def tuple(
        self,
        key: str,
        default: Any = ...,
        *,
        delimiter: str = ...,
        subcast: Callable[[Any], Any] | None = ...,
    ) -> tuple[Any, ...]: ...
    def json(self, key: str, default: Any = ...) -> Any: ...
    def datetime(self, key: str, default: Any = ...) -> Any: ...
    def date(self, key: str, default: Any = ...) -> Any: ...
    def time(self, key: str, default: Any = ...) -> Any: ...
    def timedelta(self, key: str, default: Any = ...) -> Any: ...
    def path(self, key: str, default: Any = ...) -> Any: ...
    def url(self, key: str, default: Any = ...) -> Any: ...
    def uuid(self, key: str, default: Any = ...) -> Any: ...
    def log_level(self, key: str, default: Any = ...) -> int: ...
    def enum(
        self,
        key: str,
        enum_cls: type[_T],
        default: Any = ...,
        *,
        by_value: bool = ...,
        case_sensitive: bool = ...,
    ) -> _T: ...
    def list(
        self,
        key: str,
        default: Any = ...,
        *,
        delimiter: str = ...,
        subcast: Callable[[Any], Any] | None = ...,
    ) -> list[Any]: ...
    def dj_db_url(self, key: str, default: Any = ..., **kwargs: Any) -> dict[str, Any]: ...
    def dj_email_url(self, key: str, default: Any = ..., **kwargs: Any) -> dict[str, Any]: ...
    def dj_cache_url(self, key: str, default: Any = ..., **kwargs: Any) -> dict[str, Any]: ...


def get_defaults(env: EnvLike, *, use_mailers: bool = False, use_streams: bool = False):
    """
    Get a sane and consistent set of default django settings, dotenv lookup keys & defaults and return them as a dict.

    You can put this in your settings modules like so:

    ```python
    # Environs-style adapter:
    # from environs import Env
    # env = Env()
    # env.read_env(str(ROOT_DIR / ".env.local"))
    # env.read_env(str(ROOT_DIR / ".env"))

    # TOML adapter:
    from vueda.core.config import TomlEnv, load_toml
    from vueda.core.default_settings import get_defaults
    env = TomlEnv({**load_toml(ROOT_DIR / "config.toml"), **load_toml(ROOT_DIR / "config.local.toml")})

    locals().update(get_defaults(env))
    ```

    `env` is an env-like adapter providing `__call__`, `bool`, `int`, `float`, `list`, and `dj_db_url`,
    among others.

    Email is configured through Django's deprecated `EMAIL_BACKEND` and `EMAIL_TIMEOUT` settings by
    default, since `EMAIL_BACKEND` still works on Django 6.1 and third-party email packages may not yet
    support `MAILERS`. Pass `use_mailers=True` to configure Django 6.1's `MAILERS` setting instead; see the
    [MAILERS migration guide](https://docs.djangoproject.com/en/6.1/howto/mailers-migration/).

    `VUEDA_APPS` must include `vueda.history`. VUEDA ships pghistory event models and trigger operations in
    the migrations of every app that owns a tracked model, so a configuration without the app cannot load
    the migration graph. Omitting it raises `ImproperlyConfigured`.

    Pass `use_streams=True` to enable websocket subscriptions, which needs VUEDA's `streams` extra. It adds
    `vueda.streams` to `VUEDA_APPS` when the list does not already include it, so a project keeps the
    default app list without copying it. Listing `vueda.streams` in `VUEDA_APPS` has the same effect.
    When `VUEDA_APPS` includes `vueda.streams`, `THIRD_PARTY_APPS` gains `object_streams`. When
    `VUEDA_APPS` also includes `vueda.workflow`, it gains `vueda.workflow.streams`, which captures
    workflow transitions.
    """
    email_backend = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
    # most envs will not have defaults, so we force them to be set
    return_dict = {
        "CELERY_BROKER_URL": env("CELERY_BROKER_URL", default=""),
        "TWILIO_ACCOUNT_SID": env("TWILIO_ACCOUNT_SID", default=""),
        "TWILIO_CALLER_ID": env("TWILIO_CALLER_ID", default=""),
        "TWILIO_AUTH_TOKEN": env("TWILIO_AUTH_TOKEN", default=""),
        "DEBUG": env.bool("DEBUG", default=False),
        "SECRET_KEY": env("SECRET_KEY"),  # important to not have a default
        "LOGGING": {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "verbose": {
                    "format": "%(levelname)s %(asctime)s %(module)s %(process)d %(thread)d %(message)s",
                },
                "simple_verbose": {
                    "format": "%(levelname)s %(module)s %(thread)d %(message)s",
                },
                "simple": {"format": "%(levelname)s %(message)s"},
            },
            "handlers": {
                "console": {
                    "level": "INFO",
                    "class": "logging.StreamHandler",
                    "formatter": "simple",
                },
                "file": {
                    "level": "INFO",
                    "class": "logging.handlers.RotatingFileHandler",
                    "filename": os.path.join(env("LOGS_FOLDER", default="."), "django.log"),
                    "maxBytes": 1024 * 1024 * 100,  # 100 MB
                    "backupCount": 5,
                    "formatter": "verbose",
                    "delay": True,
                },
            },
            "root": {
                "level": "INFO",
                "handlers": ["console"],
            },
        },
        "PASSWORD_HASHERS": [
            "django.contrib.auth.hashers.ScryptPasswordHasher",
        ],
        "FRONTEND_DOMAIN": env("FRONTEND_DOMAIN"),
        "FRONTEND_LOGIN_URL": env("FRONTEND_LOGIN_URL"),
        "FRONTEND_RESET_URL": env("FRONTEND_RESET_URL", "/reset-password"),
        "SITE_ID": env.int("SITE_ID", default=1),
        "LANGUAGE_CODE": env("LANGUAGE_CODE", default="en-us"),
        "TIME_ZONE": env("TIME_ZONE"),  # like "UTC" or "America/Edmonton"
        "USE_I18N": True,
        "USE_TZ": True,
        "ALLOWED_HOSTS": env.list("ALLOWED_HOSTS"),  # like "host", not "host:port" or "http(s)://host"
        "DATABASES": {"default": env.dj_db_url("DATABASE_URL")},  # like "postgres://user:password@host:5432/dbname"
        # Required, because SESSION_ENGINE below stores sessions in this cache. Django's own default
        # is LocMemCache, which each process holds privately, so an unset CACHES would divide
        # sessions across worker processes instead of failing. The URL scheme selects the backend:
        # "redis://host:6379/0?key_prefix=app-", "redis:///var/run/redis.sock" for a unix socket,
        # "rediss://" for TLS, "db://cache_table", or "locmem://" for a single-process deployment.
        # A Redis URL needs the redis client, which installs with the "redis" extra.
        "CACHES": {"default": env.dj_cache_url("CACHE_URL")},
        "EMAIL_SUBJECT_PREFIX": env("EMAIL_SUBJECT_PREFIX", default=""),
        "SESSION_ENGINE": "django.contrib.sessions.backends.cache",
        "SESSION_COOKIE_HTTPONLY": True,
        "SESSION_COOKIE_SECURE": True,
        "SESSION_COOKIE_SAMESITE": "Strict",
        "SECURE_CONTENT_TYPE_NOSNIFF": env.bool("SECURE_CONTENT_TYPE_NOSNIFF", default=True),
        "SECURE_CROSS_ORIGIN_OPENER_POLICY": env("SECURE_CROSS_ORIGIN_OPENER_POLICY", default="same-origin") or None,
        "SECURE_HSTS_SECONDS": env.int("SECURE_HSTS_SECONDS", default=31536000),  # 1 year
        "SECURE_PROXY_SSL_HEADER": ("HTTP_X_FORWARDED_PROTO", "https"),
        "SECURE_REFERRER_POLICY": env("SECURE_REFERRER_POLICY", default="same-origin") or None,
        "SITE_NAME": env("SITE_NAME"),
        "SUPPORT_EMAIL": env("SUPPORT_EMAIL"),
        # Sender for the user app's account email (password reset, welcome, two-factor codes).
        "NO_REPLY_EMAIL": env("NO_REPLY_EMAIL"),
        # csrf expects this value in post requests, so our client's js needs to be able to read it
        "CSRF_COOKIE_HTTPONLY": False,
        "CSRF_TRUSTED_ORIGINS": env.list("CSRF_TRUSTED_ORIGINS"),
        "CSRF_COOKIE_SECURE": True,
        "ROOT_URLCONF": "config.urls",
        "STATIC_ROOT": env("STATIC_ROOT"),
        "STATIC_URL": env("STATIC_URL", default="/static/"),
        "STATICFILES_DIRS": env.list("STATICFILES_DIRS"),
        "STATICFILES_FINDERS": [
            "django.contrib.staticfiles.finders.FileSystemFinder",
            "django.contrib.staticfiles.finders.AppDirectoriesFinder",
        ],
        "MEDIA_ROOT": env("MEDIA_ROOT", default="/tmp/media"),
        "MEDIA_URL": env("MEDIA_URL", default="/media/"),
        "DEFAULT_AUTO_FIELD": "django.db.models.AutoField",
        "AUTHENTICATION_BACKENDS": [
            "django.contrib.auth.backends.ModelBackend",
            "allauth.account.auth_backends.AuthenticationBackend",
        ],
        "AUTH_USER_MODEL": env("AUTH_USER_MODEL"),
        # Every validator that Django ships, then the pwned-passwords check. VUEDA's user model has one name field,
        # so the similarity check compares the password with the email and the name.
        "AUTH_PASSWORD_VALIDATORS": [
            {
                "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
                "OPTIONS": {"user_attributes": ("email", "name")},
            },
            {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
            {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
            {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
            {
                "NAME": "pwned_passwords_django.validators.PwnedPasswordsValidator",
                "OPTIONS": {
                    "error_message": "This password is compromised (view at pwnedpasswords.com).",
                    "help_message": "Please choose another password",
                },
            },
        ],
        # Convert permissions from key to value.  ie. 'view_object' looks in the db for 'read_object'.
        "PERMISSION_NAMES_MAPPING": {
            "add": "create",
            "change": "update",
            "view": "read",
        },
        "PASSWORD_RESET_TIMEOUT": 60 * 60 * 24,  # 1 day in seconds
        "MIDDLEWARE": [
            "corsheaders.middleware.CorsMiddleware",
            "django.middleware.security.SecurityMiddleware",
            "django.contrib.sessions.middleware.SessionMiddleware",
            "django.middleware.locale.LocaleMiddleware",
            "django.middleware.common.CommonMiddleware",
            "django.middleware.csrf.CsrfViewMiddleware",
            "django.contrib.auth.middleware.AuthenticationMiddleware",
            "django.contrib.messages.middleware.MessageMiddleware",
            "django.middleware.common.BrokenLinkEmailsMiddleware",
            "allauth.account.middleware.AccountMiddleware",
        ],
        "DJANGO_APPS": env.list(  # some env loaders don't do multiline lists, and the values here would be unwieldy
            "DJANGO_APPS",
            default=[
                "django.contrib.auth",
                "django.contrib.contenttypes",
                "django.contrib.sessions",
                "django.contrib.sites",
                "django.contrib.messages",
                "django.contrib.staticfiles",
                "django.contrib.postgres",
            ],
        ),
        "VUEDA_APPS": env.list(
            "VUEDA_APPS",
            default=[
                "vueda.core",
                "vueda.history",
                "vueda.info",
                "vueda.user",
                "vueda.workflow",
                "vueda.vdq",
                "vueda.release",
            ],
        ),
        "VUEDA_USER_ADAPTER": env("VUEDA_USER_ADAPTER", default="vueda.user.adapters.DefaultUserAdapter"),
        "THIRD_PARTY_APPS": env.list(
            "THIRD_PARTY_APPS",
            default=[
                "rest_framework",
                "corsheaders",
                "django_extensions",
                "django_filters",
                "generic_relations",
                "phonenumber_field",
                "anymail",
                "allauth",
                "allauth.account",
                "allauth.headless",
                "allauth.mfa",
            ],
        ),
        "LOCAL_APPS": env.list("LOCAL_APPS", default=[]),
        "MFA_ALLOW_UNVERIFIED_EMAIL": True,
        "HEADLESS_ONLY": True,
        "HEADLESS_ADAPTER": env("ALLAUTH_HEADLESS_ADAPTER", default="vueda.user.adapters.VuedaAllAuthHeadlessAdapter"),
        "ACCOUNT_ADAPTER": env("ALLAUTH_ACCOUNT_ADAPTER", default="vueda.user.adapters.VuedaAllAuthAccountAdapter"),
        "MFA_ADAPTER": env("ALLAUTH_MFA_ADAPTER", default="vueda.user.adapters.VuedaAllAuthMFAAdapter"),
        "HEADLESS_CLIENTS": ("browser",),
        "ACCOUNT_USER_MODEL_USERNAME_FIELD": None,
        "ACCOUNT_REAUTHENTICATION_TIMEOUT": env.int("ACCOUNT_REAUTHENTICATION_TIMEOUT", default=300),
        # The reauthentication methods that VUEDA's client and reauthentication views support.
        "ACCOUNT_REAUTHENTICATION_METHODS": ["password", "mfa"],
        "ACCOUNT_EMAIL_VERIFICATION": "none",
        "ACCOUNT_LOGIN_METHODS": {"email"},
        "ACCOUNT_SIGNUP_FIELDS": ["email*", "password1*", "password2*"],
        # Authenticator app codes from one 30-second step before or after the current step still work, which
        # allows for 30 seconds of clock drift on the user's phone.
        "MFA_TOTP_TOLERANCE": 1,
        # How long a code that VUEDA sends by email or SMS works, in seconds, which gives the message time to arrive.
        "VUEDA_MFA_SENT_CODE_TIMEOUT": env.int("VUEDA_MFA_SENT_CODE_TIMEOUT", default=300),
        "REST_FRAMEWORK": {
            "DEFAULT_THROTTLE_RATES": {
                "change_password": "5/min",
                "forgot_password": "20/hour",
                "totp_send_destination": "5/hour",
                "totp_send_user": "5/hour",
            },
            "NON_FIELD_ERRORS_KEY": "non_field_errors",
            "DEFAULT_RENDERER_CLASSES": [
                "vueda.core.renderers.VuedaJSONRenderer",
            ],
            "DEFAULT_AUTHENTICATION_CLASSES": [
                "rest_framework.authentication.SessionAuthentication",
            ],
            "DEFAULT_PAGINATION_CLASS": "vueda.core.pagination.VUEDAPageNumberPagination",
            "PAGE_SIZE": 100,
            "SEARCH_PARAM": "s",
            "DEFAULT_FILTER_BACKENDS": (
                # "rest_framework.filters.SearchFilter",
                "vueda.core.filters.VuedaOrderingFilter",
                # VuedaSearchFilterBackend needs to be after VuedaOrderingFilter, or ranked results will get
                # reordered.
                "vueda.core.filters.VuedaSearchFilterBackend",
                "django_filters.rest_framework.DjangoFilterBackend",
            ),
            "DEFAULT_PERMISSION_CLASSES": ["vueda.core.permissions.ObjectPermissions"],
            "UPLOADED_FILES_USE_URL": True,
            "EXCEPTION_HANDLER": "vueda.core.exceptions.debug_stack_exception_handler",
            "ORDERING_PARAM": "o",
        },
        "REST_AUTH": {
            "LOGIN_SERIALIZER": "vueda.user.serializers.LoginSerializer",
            "USER_DETAILS_SERIALIZER": "vueda.user.serializers.WhoIsSerializer",
            "TOKEN_MODEL": None,
            "TOKEN_SERIALIZER": "vueda.user.serializers.VuedaTokenSerializer",
            "OLD_PASSWORD_FIELD_ENABLED": True,
        },
        "REST_FLEX_FIELDS2": {
            "EXPAND_PARAM": "e",
            "FIELDS_PARAM": "f",
            "OMIT_PARAM": "om",
            "MAXIMUM_EXPANSION_DEPTH": 4,
        },
        "TEST_RUNNER": "django.test.runner.DiscoverRunner",
        "TEST_POSTGRES_DB": env("TEST_POSTGRES_DB", default="dbname=postgres user=postgres"),
        **{  # our custom pagination settings
            "MAX_PAGE_SIZE": 200,
            "PAGE_SIZE_QUERY_PARAM": "ps",
            "PAGE_QUERY_PARAM": "p",
            # Names the column totals a `list` request wants aggregated, e.g. `?ct=hours,product_price`.
            # Its own parameter rather than a value of the sparse-fields parameter: `f` selects row
            # fields, and a total name is never a valid `f` value. Deliberately not in
            # REST_FLEX_FIELDS2 -- that dict configures drf-flex-fields2, which never reads this.
            # Clients hold this name as a constant of their own (`COLUMN_TOTALS_PARAM` in
            # `@vueda/utils/constants` for VUEDA's client), as they do for every other wire
            # parameter, so changing it here needs a matching client change.
            "COLUMN_TOTALS_PARAM": "ct",
            # Names the relations whose request body value holds nested objects on a write, e.g.
            # `?nw=invoice_lines`. Each named relation reads its value through its expanded serializer.
            # The expand parameter shapes only the response. Not in REST_FLEX_FIELDS2, which
            # configures drf-flex-fields2, a library that never reads this parameter. Clients hold this
            # name as a constant of their own (`NESTED_WRITE_PARAM` in `@vueda/utils/constants` for
            # VUEDA's client), so changing it here needs a matching client change.
            "NESTED_WRITE_PARAM": "nw",
        },
        **{  # CORS settings, which we use for both django-cors-headers and asgi-cors-middleware
            "CORS_ALLOWED_ORIGINS": env.list("CORS_ALLOWED_ORIGINS"),
            "CORS_ALLOW_METHODS": [
                "DELETE",
                "GET",
                "OPTIONS",
                "PATCH",
                "POST",
                "PUT",
            ],
            "CORS_ALLOW_HEADERS": [
                "accept",
                "accept-encoding",
                "content-type",
                "user-agent",
                "x-csrftoken",
                "x-requested-with",
                "dry-run",
                "acknowledge-warnings",
            ],
            "CORS_EXPOSE_HEADERS": [
                "content-disposition",
                "retry-after",
            ],
            "CORS_PREFLIGHT_MAX_AGE": 86400,  # 24 hours
            "CORS_ALLOW_CREDENTIALS": True,
        },
        **{  # our own settings regarding to `vueda update` cli.
            "DATABASE_BACKUP_DIR": env("DATABASE_BACKUP_DIR"),
            "PACKAGE_MANAGER": env("PACKAGE_MANAGER", default="auto"),  # auto, uv, pipenv
        },
    }
    if use_mailers:
        return_dict["MAILERS"] = {"default": {"BACKEND": email_backend, "OPTIONS": {"timeout": 5}}}
    else:
        return_dict["EMAIL_BACKEND"] = email_backend
        return_dict["EMAIL_TIMEOUT"] = 5
    if email_backend == "anymail.backends.mailgun.EmailBackend":
        return_dict.update(
            {
                "ANYMAIL_MAILGUN_API_KEY": env("ANYMAIL_MAILGUN_API_KEY"),
                "ANYMAIL_MAILGUN_SENDER_DOMAIN": env("ANYMAIL_MAILGUN_SENDER_DOMAIN"),
                "ANYMAIL_MAILGUN_API_URL": env("ANYMAIL_MAILGUN_API_URL", default="https://api.mailgun.net/v3"),
                "ANYMAIL_MAILGUN_WEBHOOK_SIGNING_KEY": env("ANYMAIL_MAILGUN_WEBHOOK_SIGNING_KEY"),
                "ANYMAIL_WEBHOOK_SECRET": env("ANYMAIL_WEBHOOK_SECRET"),
            }
        )
    if return_dict["DEBUG"]:
        return_dict["CORS_PREFLIGHT_MAX_AGE"] = 600  # 10 minutes

    try:
        import drf_spectacular  # noqa F401
    except ImportError:
        pass
    else:
        spectacular_tags = [
            {
                "name": "vueda.info",
                "x-displayName": "Info",
                "description": (
                    "This model is used to fetch information about models in the project.  It can return "
                    "information about fields, permissions, actions, expands, filtering, and ordering."
                ),
            },
        ]
        if "vueda.workflow" in return_dict["VUEDA_APPS"]:
            spectacular_tags.append(
                {
                    "name": "vueda.workflow",
                    "x-displayName": "Workflow",
                    "description": (
                        "This model is used to provide workflow for models in the project that need it.  "
                        "It provides a way to get information about the workflow, states, transitions, and the "
                        "state an object is in.  It also provides a way to execute a transition on an object."
                    ),
                },
            )
        spectacular_tags.append(
            {
                "name": "vueda.user",
                "x-displayName": "User",
                "description": (
                    "This model is used to provide a way to login, logout, and retrieve the logged in users details."
                ),
            }
        )
        return_dict["THIRD_PARTY_APPS"] += ["drf_spectacular"]
        return_dict["REST_FRAMEWORK"]["DEFAULT_SCHEMA_CLASS"] = "vueda.core.open_api.VuedaAutoSchema"
        return_dict["SPECTACULAR_SETTINGS"] = {
            "TITLE": "VUEDA API",
            "DESCRIPTION": (
                "VUEDA is designed for projects that integrate Vue.js frontends with Django REST "
                "Framework backends. This server library enhances Django's native authentication and permissions "
                "systems with default DRF classes and optimizes integration with django-filter, drf-flex-fields2, "
                "and drf-writable-nested. It offers essential out-of-the-box functionalities such as custom "
                "workflow management, audit trails (with DRF support for django-pghistory), and row-level "
                "permissions. Additionally, vueda-server provides DRF classes to expose Django model details to "
                "the frontend, filtered by user permissions. It is built with customization in mind, offering most "
                "features as base classes that can be extended in your application, ensuring both control and "
                "adaptability."
            ),
            "VERSION": "1.0.0",
            "TAGS": spectacular_tags,
            "COMPONENT_SPLIT_PATCH": False,
            "SHOW_REQUEST_BODY": True,
            "SHOW_RESPONSE_BODY": True,
            "DEFAULT_MODEL_DEPTH": None,
            "SERVE_INCLUDE_SCHEMA": False,
            "SERVE_PERMISSIONS": ["vueda.core.permissions.HasListPermission"],
            "PARSER_WHITELIST": ["rest_framework.parsers.JSONParser"],
            "PREPROCESSING_HOOKS": [
                "vueda.core.spectacular_hooks.preprocessing_hooks",
                "vueda.core.spectacular_hooks.register_cart_with_model_info",
            ],
            "POSTPROCESSING_HOOKS": [
                "drf_spectacular.hooks.postprocess_schema_enums",
                "vueda.core.spectacular_hooks.postprocess_schema_components",
            ],
            # We want to sort everying except the path parameters, so we do this manually in the VuedaAutoSchema.
            "SORT_OPERATION_PARAMETERS": False,
        }

    return_dict["DATABASES"]["default"]["ATOMIC_REQUESTS"] = True
    if "OPTIONS" not in return_dict["DATABASES"]["default"]:
        return_dict["DATABASES"]["default"]["OPTIONS"] = {}
    if return_dict["DATABASES"]["default"].get("ENGINE") in _POSTGRES_ENGINES:
        return_dict["DATABASES"]["default"]["OPTIONS"]["isolation_level"] = IsolationLevel.REPEATABLE_READ
    # non-zero has been known to cause issues with some databases with timeouts
    return_dict["DATABASES"]["default"]["CONN_MAX_AGE"] = 0
    # Django loads the migrations of every installed app whatever else is installed, and VUEDA ships
    # event models and trigger operations in the migrations of each app that owns a tracked model.
    # Those migrations depend on a pghistory node, so a configuration without the app cannot load
    # the graph.
    if "vueda.history" not in return_dict["VUEDA_APPS"]:
        raise ImproperlyConfigured(
            "'vueda.history' is required in VUEDA_APPS. VUEDA ships pghistory event models and "
            "trigger operations in the migrations of every app that owns a tracked model, and those "
            "migrations depend on the pghistory app, so omitting it stops Django from loading the "
            "migration graph. To stop tracking a model, declare 'class Vueda' with a 'History' "
            "section setting 'enabled = False' on it."
        )
    return_dict["THIRD_PARTY_APPS"] = [*return_dict["THIRD_PARTY_APPS"], "pgtrigger", "pghistory"]
    # Websocket subscriptions are optional. Their workflow capture lives in its own app, because its
    # proxy model and trigger migration must exist exactly when both streams and workflow are installed.
    if use_streams and "vueda.streams" not in return_dict["VUEDA_APPS"]:
        return_dict["VUEDA_APPS"] = [*return_dict["VUEDA_APPS"], "vueda.streams"]
    # Each app joins its list once, so a project that already lists one does not install it twice.
    if "vueda.streams" in return_dict["VUEDA_APPS"]:
        if "object_streams" not in return_dict["THIRD_PARTY_APPS"]:
            return_dict["THIRD_PARTY_APPS"] = [*return_dict["THIRD_PARTY_APPS"], "object_streams"]
        if "vueda.workflow" in return_dict["VUEDA_APPS"] and "vueda.workflow.streams" not in return_dict["VUEDA_APPS"]:
            return_dict["VUEDA_APPS"] = [*return_dict["VUEDA_APPS"], "vueda.workflow.streams"]
    # Names the acting user and request behind every event a request produces. Position is part of
    # the contract: it reads request.user, so it must follow AuthenticationMiddleware, and
    # everything it should attribute has to run inside it. vueda_history.W001 and W002 report a
    # project that drops or reorders it.
    middleware = list(return_dict["MIDDLEWARE"])
    after = middleware.index("django.contrib.auth.middleware.AuthenticationMiddleware") + 1
    middleware.insert(after, "vueda.history.middleware.VuedaHistoryMiddleware")
    return_dict["MIDDLEWARE"] = middleware
    # Protect event tables from updates and deletes. A purge must use pgtrigger.ignore. A project
    # override would diverge from the trigger SQL in the shipped migrations, so this is not a
    # setdefault.
    return_dict["PGHISTORY_APPEND_ONLY"] = True
    # An event column must accept every value that its tracked column has ever accepted, because
    # append-only rows cannot be rewritten to meet a stricter rule. Every copied event field therefore
    # allows NULL. track_model() also drops the length and precision limits, and keeps pgh_obj
    # NOT NULL. This is written into the shipped migrations, so it is not a setdefault.
    return_dict["PGHISTORY_FIELD"] = pghistory_config.Field(null=True)
    # Stamp each event with the moment of its own write. pghistory's default, NOW(), is the
    # transaction's start time, which would give every event of one request the same timestamp and
    # leave the history API unable to order them. Grouping does not need that shared time: a
    # context row already identifies the action. Like append-only, this is written into the trigger
    # SQL, so it is not a setdefault.
    return_dict["PGHISTORY_CREATED_AT_FUNCTION"] = "clock_timestamp()"
    # Keep pghistory's ContextForeignKey, row-level trigger, and indexing defaults.
    # VUEDA defines no retention policy.
    return_dict["INSTALLED_APPS"] = (
        return_dict["DJANGO_APPS"]
        + return_dict["VUEDA_APPS"]
        + return_dict["THIRD_PARTY_APPS"]
        + return_dict["LOCAL_APPS"]
    )
    return return_dict


def get_production_defaults(env: EnvLike):
    """
    Additional settings for production environments, causing env to require things that aren't required in development.
    """
    return {
        **{  # sentry settings
            "SENTRY_DSN": env("SENTRY_DSN"),  # like "https://{longhash}@{shorthash}.ingest.us.sentry.io/{someid}"
            "SENTRY_LOG_LEVEL": env.int("SENTRY_LOG_LEVEL", default=logging.INFO),
            "SENTRY_ENVIRONMENT": env("SENTRY_ENVIRONMENT", default="production"),
            "SENTRY_TRACES_SAMPLE_RATE": env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.1),
        },
    }
