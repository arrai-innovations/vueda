---
title: Serve the OpenAPI Schema
type: how-to
audience: integrator
status: draft
---

# Serve the OpenAPI Schema

When [drf-spectacular](https://drf-spectacular.readthedocs.io/en/stable/) is installed, VUEDA can describe its API as an OpenAPI schema. The schema lists every route, every serializer component, and every field name. VUEDA therefore serves the schema only to users who hold `auth.list_permission`, the same permission that the {@term Permissions and Workflow Overview} requires.

## Before You Begin

- drf-spectacular is installed. When it is installed, [`get_defaults`]{@api py:function:vueda.core.default_settings.get_defaults} adds `drf_spectacular` to the installed apps and sets `SPECTACULAR_SETTINGS`.
- The project includes the [`vueda.info` URLs]{@api py:module:vueda.info.urls}. The template app mounts them under `routes/`.

## Fetch the Schema in Debug Mode

The schema route exists only when {@api ext:django:setting:DEBUG} is on and drf-spectacular is installed.

1. Sign in to the server with an account that holds `auth.list_permission`, directly or through a group. In debug mode, `/routes/vueda.user/dev-login/` serves a Django login form.
2. Open `/routes/vueda.info/schema/`. On a local template app, the full URL is `http://localhost:8000/routes/vueda.info/schema/`.

The route returns YAML. Add `?format=json` to the URL for JSON.

A signed-in user without `auth.list_permission` gets `403`. With VUEDA's default session authentication, a request with no credentials also gets `403`. An authentication class that sends a `WWW-Authenticate` header, such as token authentication, makes that response `401`. With `DEBUG` off, the route returns `404`.

## Write the Schema at Build Time

To generate client code or publish the schema outside debug mode, write the schema to a file:

```sh
python manage.py spectacular --format openapi-json --file schema.json
```

The command builds the schema without a request, so no permission check applies to it. Run it in your build, and keep the file out of any directory that your web server serves publicly.

## Mount the Schema View Yourself

A project can mount drf-spectacular's `SpectacularAPIView` in its own URL configuration, for example to serve the schema in production. `get_defaults` sets drf-spectacular's `SERVE_PERMISSIONS` setting to [`HasListPermission`]{@api py:class:vueda.core.permissions.HasListPermission}. That view therefore requires `auth.list_permission` as well.

To serve the schema to anyone, override the setting after you apply the defaults:

```python
SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"] = ["rest_framework.permissions.AllowAny"]
```

A public schema shows every model, field name, and filter name to requesters who cannot read those models. Make the schema public only when your API has no such information to protect.

The setting applies only to schema views that your project mounts. The debug route at `/routes/vueda.info/schema/` requires `auth.list_permission` whatever `SERVE_PERMISSIONS` holds.
