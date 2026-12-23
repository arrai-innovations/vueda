---
title: Send Account Emails
type: how-to
audience: integrator
status: draft
---

# Send Account Emails

This guide shows how to let staff send a user a password reset link by email, and how to change the text of the emails that VUEDA sends about an account.

The link that a member of staff sends also works for a user who has never set a password. Users can request a link themselves through the forgot password form. [Choose Who Receives a Link](build-auth-views.md#choose-who-receives-a-link) describes which accounts the form sends a link to.

## Before You Begin

- The client has a `reset-password` route, and the server sets `FRONTEND_DOMAIN` and `FRONTEND_RESET_URL`. [Add the Forgot and Reset Password Flow](build-auth-views.md#add-the-forgot-and-reset-password-flow) gives the steps. The link in the email opens the `reset-password` route.
- The server can send email through the adapter that `VUEDA_USER_ADAPTER` names.
- The model has a registered viewset that inherits from {@api py:class:vueda.core.viewsets.VuedaViewSet}. The model can be your user model or a model that links to a user.

## Let Staff Send a Password Reset Email

The examples use a `myapp.Member` model. A member can link to a user, and a new member has no user yet:

```python
class Member(VuedaModel):
    name = models.CharField(max_length=255)
    club_name = models.CharField(max_length=255)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
```

### Declare the Permission

The action requires a `send_password_reset_<model_name>` permission on the viewset's model.

1. Declare the permission in the model's {@api ext:django:django.db.models.Options.permissions}:

    ```python
    class Member(VuedaModel):
        # the fields above

        class Meta(VuedaModel.Meta):
            permissions = [("send_password_reset_member", "Can send a password reset email to a member")]
    ```

    For a user model named `User`, the codename is `send_password_reset_user`.

2. Run `python manage.py makemigrations` and `python manage.py migrate`.
3. Give the permission to each group that may send the email, together with `myapp.read_member`. [Manage Groups and Generate Group Migrations](manage-groups.md) describes how to grant a permission and write its migration.

A user who holds only `myapp.update_member` cannot send the email. The server answers their request with `403`.

### Add the Action

Add {@api py:class:vueda.core.viewsets.SendPasswordResetActionViewSetMixin} before `VuedaViewSet`:

```python
from vueda.core.viewsets import SendPasswordResetActionViewSetMixin
from vueda.core.viewsets import VuedaViewSet


class MemberViewSet(SendPasswordResetActionViewSetMixin, VuedaViewSet):
    queryset = Member.objects.select_related("user")
    serializer_class = MemberSerializer

    def get_password_reset_user(self, instance):
        return instance.user
```

The order of the base classes matters. The mixin's [`get_permissions`]{@api py:function:vueda.core.viewsets.SendPasswordResetActionViewSetMixin.get_permissions} adds the check for the send permission, and Python uses that method only when the mixin comes first. If your viewset overrides `get_permissions`, call `super().get_permissions()` and keep the {@api py:class:vueda.core.permissions.SendPasswordResetPermissions} instance that it returns. Without that instance, the action raises `ImproperlyConfigured` and sends no email.

[`get_password_reset_user`]{@api py:function:vueda.core.viewsets.SendPasswordResetActionViewSetMixin.get_password_reset_user} returns the user who receives the email. Return `None` for a row that has no user. A viewset for the user model does not need this method. `select_related` loads the users of a bulk request in the same query as the rows.

The mixin adds a {@term Bulk Action} named `send_password_reset`. The client offers it, as `send-password-reset`, to users who may send the email. {@api vue:component:ViewAction} asks for confirmation before it sends the request.

### Know Which Rows the Action Refuses

The action checks every row before it sends an email. It refuses these rows:

- a row whose `is_active` is false
- a row that has no user
- a row whose user is inactive

When the action refuses any row, it answers `400` and sends no email. Each error names the row's primary key and the reason. A dry run, which the confirmation view sends when it opens, makes the same checks and sends no email.

If an error stops the action before it finishes, what happens to the emails depends on whether `vueda.vdq` is installed. With `vueda.vdq` installed and `ATOMIC_REQUESTS` on, as `get_defaults` sets it, the request's transaction rolls back and no email leaves. Without `vueda.vdq`, the server has already sent the emails for the earlier rows.

### Check Your Row Rules

The action checks each row for both `read_member` and `send_password_reset_member`. Each check runs the model's {@term Row-Level Permissions} instance hooks and its {@term State Permission} rules, so a user cannot send to a row that they may not read. A bulk request also runs the queryset hooks, for `send_password_reset_member` only. Put a rule that must hold for every request in `check_instance`.

A state rule can deny the action for a row. A state rule that grants the permission does not admit a user who does not hold it.

A rule that names only `update` does not limit this action. To limit the action, compare the hook's `perm` argument. This rule stops a member from sending the email to themselves:

```python
@classmethod
def check_instance(cls, model, obj, perm, user, perm_type):
    if perm == "myapp.send_password_reset_member" and obj.user_id == user.pk:
        return False
    return None
```

Use `perm` here because queryset hooks and instance hooks receive different `perm_type` values for this permission. [Row-Level Hooks](../reference/permissions.md#row-level-hooks) lists them.

The action also applies the viewset's other permission classes, but it replaces {@api py:class:vueda.core.permissions.ObjectPermissions} and any subclass of it. If your subclass adds a rule that this action needs, move the rule to a permission class of its own.

### Send a Different Email

The default email uses the `password_reset` template. To use another template, or to add details from the row, override [`send_password_reset_email`]{@api py:function:vueda.core.viewsets.SendPasswordResetActionViewSetMixin.send_password_reset_email}:

```python
from django.conf import settings

from vueda.user.adapters import get_adapter


class MemberViewSet(SendPasswordResetActionViewSetMixin, VuedaViewSet):
    # the attributes and method above

    def send_password_reset_email(self, instance, user):
        context = {
            "club_name": instance.club_name,
            "reset_url": user.generate_reset_url(),
            "support_email": settings.SUPPORT_EMAIL,
        }
        get_adapter().send_mail(user.email, user.name, "member_password_reset", context)
```

The action calls this method once for each row, after it has checked permissions for every row and refused none of the rows. Add `member_password_reset` to your adapter, as the next section shows.

## Change the Text of an Account Email

The adapter's `template_prefix_mapping` maps each email to a template prefix:

| Email             | Sent when                                                                           | Context                                   |
| ----------------- | ----------------------------------------------------------------------------------- | ----------------------------------------- |
| `welcome_user`    | A write through `UserSerializer` creates a user with `send_welcome_email_on_create` | `reset_url`, `login_url`, `support_email` |
| `forgot_password` | A user who may receive a link submits the forgot password form                      | `reset_url`, `user`                       |
| `password_reset`  | A user runs the `send_password_reset` action                                        | `reset_url`, `login_url`, `support_email` |
| `totp_code`       | A user asks for a two-factor code by email                                          | `code`                                    |

Every email also receives `email`, the recipient's address, and `site_name`.

1. Subclass {@api py:class:vueda.user.adapters.DefaultUserAdapter} and point the email at your own prefix:

    ```python
    from vueda.user.adapters import DefaultUserAdapter


    class UserAdapter(DefaultUserAdapter):
        template_prefix_mapping = {
            **DefaultUserAdapter.template_prefix_mapping,
            "password_reset": "myapp/email/password_reset",
            "member_password_reset": "myapp/email/member_password_reset",
        }
    ```

    Keep the entries of `DefaultUserAdapter`, as this example does. An email without an entry raises `KeyError` when VUEDA sends it.

2. Add the templates to your app. `<prefix>_subject.txt` holds the subject. `<prefix>_message.txt` and `<prefix>_message.html` hold the body. Add at least one of the two.

    ```text
    myapp/templates/myapp/email/password_reset_subject.txt
    myapp/templates/myapp/email/password_reset_message.txt
    ```

3. Set `VUEDA_USER_ADAPTER` to the import path of your class, such as `myapp.adapters.UserAdapter`.

::: warning
A template in your app at VUEDA's own path, such as `email/password_reset_message.txt`, has no effect under the default app order. `get_defaults` lists VUEDA's apps before yours, and Django uses the first match.
:::

## Check the Result

Sign in as a user who holds only `myapp.read_member`, `myapp.list_member`, and `myapp.send_password_reset_member`.

1. Open a member who has an active user, run the action, and confirm it. The user receives one email. Open its link in a private browser window, because the `reset-password` route turns away a signed-in user. The reset password view opens.
2. Select several members in the list and run the action. Each user receives one email.
3. Select several members again, including one who has no user, and run the action. The confirmation view shows the error, and nobody receives an email.
4. Sign in as a user who holds `myapp.update_member` without the send permission. The client does not offer the action.
