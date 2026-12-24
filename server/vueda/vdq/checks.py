"""System checks for the VDQ email categories and registered emails."""

__all__ = ("check_email_registry",)

from django.apps import apps
from django.conf import settings
from django.core.checks import Error
from django.core.checks import Warning as CheckWarning
from django.utils.module_loading import import_string

from vueda.vdq.registry import email_category_overrides
from vueda.vdq.registry import registered_email_categories
from vueda.vdq.registry import registered_emails


def _permission_is_declared(permission: str) -> bool:
    """
    Return whether a model declares ``permission``, a name such as ``"vueda_vdq.read_standard_content"``.

    A model declares a permission in ``Meta.permissions``, or through ``Meta.default_permissions`` as
    ``<action>_<model name>``. The check reads the models, not the database, so it also works before ``migrate``.
    """
    app_label, _, codename = permission.partition(".")
    if not codename:
        return False
    try:
        app_config = apps.get_app_config(app_label)
    except LookupError:
        return False
    for model in app_config.get_models():
        opts = model._meta
        if any(name == codename for name, _ in opts.permissions):
            return True
        if any(f"{action}_{opts.model_name}" == codename for action in opts.default_permissions):
            return True
    return False


def _adapter_email_codes() -> tuple[str, ...]:
    """Return the email codes of the configured user adapter, or none when ``vueda.user`` is not installed."""
    if not apps.is_installed("vueda.user"):
        return ()
    adapter_path = getattr(settings, "VUEDA_USER_ADAPTER", None)
    if not adapter_path:
        return ()
    try:
        adapter_class = import_string(adapter_path)
    except ImportError:
        return ()
    # Read the mapping from an instance, as get_adapter() makes one, so that codes that the adapter adds in
    # __init__ count too. An adapter that cannot be made without arguments falls back to its class.
    try:
        adapter = adapter_class()
    except Exception:
        adapter = adapter_class
    return tuple(getattr(adapter, "template_prefix_mapping", {}))


def check_email_registry(app_configs, **kwargs):
    """
    Report VDQ email registrations that would hide or expose an email's content by mistake.

    - ``vueda_vdq.E001``: a registered email names a category that is not registered. Nobody can read its content.
    - ``vueda_vdq.E002``: an override names an email code that is not registered.
    - ``vueda_vdq.E003``: an override names a category that is not registered. Nobody can read the email's content.
    - ``vueda_vdq.E004``: a category's content permission is not declared on any model, so no group can be given it.
    - ``vueda_vdq.W001``: the user adapter sends an email whose code is not registered. Its content is in the
      ``security`` category, so a user who may read only standard emails cannot read it.
    """
    errors = []
    categories = registered_email_categories()
    emails = registered_emails()

    for code, email in emails.items():
        if email.category not in categories:
            errors.append(
                Error(
                    f"The VDQ email {code!r} is registered in the category {email.category!r}, which is not "
                    "registered.",
                    hint="Register the category with vueda.vdq.registry.register_email_category().",
                    id="vueda_vdq.E001",
                )
            )

    for code, category in email_category_overrides().items():
        if code not in emails:
            errors.append(
                Error(
                    f"override_email_category() names the VDQ email {code!r}, which is not registered.",
                    hint="Register the email with vueda.vdq.registry.register_email(), or remove the override.",
                    id="vueda_vdq.E002",
                )
            )
        if category not in categories:
            errors.append(
                Error(
                    f"override_email_category() moves the VDQ email {code!r} into the category {category!r}, which "
                    "is not registered.",
                    hint="Register the category with vueda.vdq.registry.register_email_category().",
                    id="vueda_vdq.E003",
                )
            )

    for name, category in categories.items():
        if not _permission_is_declared(category.content_permission):
            errors.append(
                Error(
                    f"The VDQ email category {name!r} uses the content permission {category.content_permission!r}, "
                    "which no model declares.",
                    hint=(
                        "Name the permission as '<app_label>.<codename>', and declare the codename in a model's "
                        "Meta.permissions."
                    ),
                    id="vueda_vdq.E004",
                )
            )

    for code in _adapter_email_codes():
        if code not in emails:
            errors.append(
                CheckWarning(
                    f"The user adapter sends the email {code!r}, which is not registered with VDQ, so its content is "
                    "in the 'security' category.",
                    hint=(
                        "Register the email with vueda.vdq.registry.register_email(). An email that carries a link "
                        "or a code belongs in a security category, with content_expires_after set to the secret's "
                        "lifetime. An ordinary email belongs in the standard category, so that "
                        "read_standard_content shows it."
                    ),
                    id="vueda_vdq.W001",
                )
            )

    return errors
