"""Django forms and formsets for managing workflows, states, and transitions."""

__all__ = (
    "FilteredInlineSelectsInlineFormsetBase",
    "FilteredSelectsModelFormset",
    "FilteredTransitionSelectsInlineFormset",
    "FilteredWorkflowSelectsInlineFormset",
    "InitialStateFormSet",
    "RemoveHistoricalPermissionsForm",
    "StateFormSet",
    "StateModelFormSet",
    "StatePermissionFormSet",
    "TransitionFormSet",
    "TransitionModelFormSet",
    "TransitionPermissionFormSet",
    "TransitionSourceFormSet",
    "TransitionTargetForm",
    "ValidateStateNotUsedForm",
    "ValidateTransitionNotUsedForm",
    "WorkflowAddForm",
    "WorkflowEditForm",
    "WorkflowModelAddFormSet",
    "WorkflowModelEditFormSet",
    "WorkflowPermissionFormSet",
    "add_target_source_errors",
)

import operator

from django import forms
from django.conf import settings
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType
from django.db.models import Case
from django.db.models import IntegerField
from django.db.models import When
from django.utils.translation import gettext_lazy as _

from vueda.core.exceptions import VuedaValidationError
from vueda.core.fields import form as core_form
from vueda.workflow import models
from vueda.workflow.globals import CLASSES_TO_HIDE_FROM_WORKFLOW_MANAGEMENT


def _workflow_content_type_queryset():
    apps_without_migrations = set()
    for app_label, model in settings.MIGRATION_MODULES.items():
        if model is None:
            apps_without_migrations.add(app_label)

    # Remove the historical content types, vueda.workflow, and django.contrib apps.
    excluded_ids = [
        content_type.pk
        for content_type in ContentType.objects.all()
        if content_type.model_class() is None
        or content_type.model_class() is not None
        and (
            issubclass(content_type.model_class(), CLASSES_TO_HIDE_FROM_WORKFLOW_MANAGEMENT)
            or hasattr(content_type.model_class(), "pgh_tracked_model")
            or content_type.model_class()._meta.abstract
        )
        or content_type.app_label
        in ("workflow", "auth", "contenttypes", "sessions", "sites") + tuple(apps_without_migrations)
    ]
    content_types = ContentType.objects.exclude(pk__in=excluded_ids)

    # Get the content type pks sorted by how they are displayed.
    sorted_content_types = tuple(content_types)
    for content_type in sorted_content_types:
        model = content_type.model_class()
        content_type.ordering_name = f"{model._meta.app_config.name} | {model._meta.verbose_name}"
    sorted_content_types = sorted(content_types, key=operator.attrgetter("ordering_name"))

    return content_types.order_by(
        Case(
            *[When(pk=pk, then=pos) for pos, pk in enumerate(x.pk for x in sorted_content_types)],
            output_field=IntegerField(),
        )
    )


class WorkflowAddForm(forms.ModelForm):
    content_type = core_form.ContentTypeModelChoiceField(queryset=ContentType.objects.none())
    name = forms.CharField(max_length=255, required=True)

    class Meta:
        model = models.Workflow
        fields = [
            "content_type",
            "name",
            "code",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["content_type"].queryset = _workflow_content_type_queryset()


class WorkflowEditForm(forms.ModelForm):
    name = forms.CharField(max_length=255, required=True)

    class Meta:
        model = models.Workflow
        fields = [
            "name",
            "code",
        ]


class RemoveHistoricalPermissionsForm(forms.ModelForm):
    permission = forms.ModelChoiceField(queryset=Permission.objects.none())

    class Meta:
        model = models.WorkflowPermission
        fields = [
            "permission",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # A history record is not something a project grants permission on. pghistory marks its
        # event models with ``pgh_tracked_model``.
        excluded_ids = [
            content_type.pk
            for content_type in ContentType.objects.all()
            if content_type.model_class() is not None and hasattr(content_type.model_class(), "pgh_tracked_model")
        ]
        self.fields["permission"].queryset = Permission.objects.exclude(content_type_id__in=excluded_ids).order_by(
            "content_type__app_label", "content_type__model", "codename"
        )


class ValidateStateNotUsedForm(forms.ModelForm):
    class Meta:
        model = models.State
        fields = [
            "name",
            "code",
        ]

    def clean(self):
        cleaned_data = super().clean()

        if "DELETE" in self.changed_data:
            used_by = []
            errors = []

            if self.instance.object_states.exists():
                errors.append("This state is used by objects in the site.  It cannot be deleted.")

            if self.instance.state_permissions.exists():
                used_by.append("State Permissions")

            if self.instance.transition_sources.exists():
                used_by.append("Transition Sources")

            if self.instance.transitions.exists():
                used_by.append("Transitions")

            if used_by:
                errors.append(
                    f"This state is used by {', '.join(used_by)}.  Please delete these before deleting the state."
                )

            # If you are deleting the initial state as well as the state, then allow deletion.
            if (
                self.instance.workflow.initial_state
                and self.instance == self.instance.workflow.initial_state.state
                and "initial_state-0-DELETE" not in self.data
            ):
                errors.append("This state is used by Initial State.  You can delete it at the same time as the state.")

            if errors:
                raise VuedaValidationError({"DELETE": errors})

        return cleaned_data


TARGET_IS_SOURCE_ERROR = _("A transition cannot list its own target state as a source.")


class TransitionTargetForm(forms.ModelForm):
    """A transition form whose target select leaves out the transition's sources.

    A transition whose target is one of its own sources would leave an object in the state that it started in.
    The form removes the saved sources of its own transition from the target select. Ignored sources are removed
    too. Validation uses the same select, so the form refuses a posted target that is one of those sources.
    """

    class Meta:
        model = models.Transition
        fields = [
            "name",
            "code",
            "target",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk is not None:
            target = self.fields["target"]
            target.queryset = target.queryset.exclude(transition_sources__transition=self.instance)


class ValidateTransitionNotUsedForm(TransitionTargetForm):
    class Meta:
        model = models.Transition
        fields = [
            "name",
            "code",
            "target",
        ]

    def clean(self):
        cleaned_data = super().clean()

        if "DELETE" in self.changed_data:
            used_by = []
            if self.instance.transition_permissions.exists():
                used_by.append("Transition Permissions")

            if self.instance.transition_sources.exists():
                used_by.append("Transition Sources")

            if used_by:
                raise VuedaValidationError({"DELETE": f"This transition is used by {', '.join(used_by)}"})

        return cleaned_data


class FilteredSelectsModelFormset(forms.models.BaseModelFormSet):
    def get_form_kwargs(self, index):
        form_kwargs = super().get_form_kwargs(index)
        for field_name, field in self.form.base_fields.items():
            if isinstance(field, forms.ModelChoiceField) and field_name in {"target"}:
                if not hasattr(field, "_original_queryset"):
                    field._original_queryset = field.queryset
                if self.queryset:  # This is None when adding.
                    field.queryset = field._original_queryset.filter(
                        workflow_id__in=self.queryset.values_list("workflow_id", flat=True)
                    )
        return form_kwargs


class FilteredInlineSelectsInlineFormsetBase(forms.models.BaseInlineFormSet):
    filtered_fields = {}
    filtered_by_instance_field = None

    def get_form_kwargs(self, index):
        form_kwargs = super().get_form_kwargs(index)
        for field_name, field in self.form.base_fields.items():
            if isinstance(field, forms.ModelChoiceField) and field_name in self.filtered_fields:
                # Because we are changing the queryset on the class, in order to display select boxes that
                # are filtered correctly, we need to store the original queryset/  Otherwise, when you
                # look at the second object of a specific type, we would end up with an empty select box.
                if not hasattr(field, "_original_queryset"):
                    field._original_queryset = field.queryset
                filtered_by_value = getattr(
                    self.instance,
                    self.filtered_by_instance_field,
                )
                field.queryset = field._original_queryset.filter(workflow_id=filtered_by_value)
        return form_kwargs


class FilteredWorkflowSelectsInlineFormset(FilteredInlineSelectsInlineFormsetBase):
    filtered_fields = frozenset({"state", "target"})
    filtered_by_instance_field = "pk"


class FilteredTransitionSelectsInlineFormset(FilteredInlineSelectsInlineFormsetBase):
    """A transition's source formset whose source select leaves out the transition's target state.

    Validation uses the same select, so the formset refuses a posted source that is the target state, whether or
    not the source is ignored.
    """

    filtered_fields = frozenset({"source"})
    filtered_by_instance_field = "workflow_id"

    def get_form_kwargs(self, index):
        form_kwargs = super().get_form_kwargs(index)
        if self.instance.target_id is not None:
            field = self.form.base_fields["source"]
            field.queryset = field.queryset.exclude(pk=self.instance.target_id)
        return form_kwargs


def add_target_source_errors(transition_form, source_formset):
    """Add an error to each source form whose posted source is the posted target state.

    The target select and the source select each leave out what the saved transition already holds. A single
    POST can change the target and add a matching source together, and neither select catches that. Call this
    after both are valid. Returns True when it added no error.
    """
    target = transition_form.cleaned_data.get("target")
    if target is None:
        return True

    valid = True
    for form in source_formset.forms:
        cleaned_data = getattr(form, "cleaned_data", None)
        if not cleaned_data or cleaned_data.get("DELETE"):
            continue
        if cleaned_data.get("source") == target:
            form.add_error("source", TARGET_IS_SOURCE_ERROR)
            valid = False
    return valid


# Using a class for the model formset requires the FORM_RENDERER setting to be set.
# Using this function doesn't require the setting to be set.
WorkflowModelAddFormSet = forms.modelformset_factory(
    models.Workflow,
    extra=0,
    fields=[
        "content_type",
        "name",
        "code",
    ],
    form=WorkflowAddForm,
    help_texts={
        "code": _("lowercase with underscores"),
    },
    min_num=1,  # So an empty form causes validation errors.
)


WorkflowModelEditFormSet = forms.modelformset_factory(
    models.Workflow,
    extra=0,
    fields=[
        "name",
        "code",
    ],
    form=WorkflowEditForm,
    help_texts={
        "code": _("lowercase with underscores"),
    },
    min_num=1,  # So an empty form causes validation errors.
)


WorkflowPermissionFormSet = forms.inlineformset_factory(
    models.Workflow,
    models.WorkflowPermission,
    extra=1,
    fields=[
        "permission",
    ],
    fk_name="workflow",
    form=RemoveHistoricalPermissionsForm,
)


InitialStateFormSet = forms.inlineformset_factory(
    models.Workflow,
    models.InitialState,
    extra=0,
    fields=[
        "state",
    ],
    fk_name="workflow",
    min_num=1,
    max_num=1,
    formset=FilteredWorkflowSelectsInlineFormset,
)


StateFormSet = forms.inlineformset_factory(
    models.Workflow,
    models.State,
    extra=1,
    fields=[
        "name",
        "code",
    ],
    fk_name="workflow",
    form=ValidateStateNotUsedForm,
    help_texts={
        "code": _("lowercase with underscores"),
    },
)


TransitionFormSet = forms.inlineformset_factory(
    models.Workflow,
    models.Transition,
    extra=1,
    fields=[
        "name",
        "code",
        "target",
    ],
    fk_name="workflow",
    form=ValidateTransitionNotUsedForm,
    formset=FilteredWorkflowSelectsInlineFormset,
    help_texts={
        "code": _("lowercase with underscores"),
    },
)


StateModelFormSet = forms.modelformset_factory(
    models.State,
    extra=0,
    fields=[
        "name",
        "code",
    ],
    help_texts={
        "code": _("lowercase with underscores"),
    },
    min_num=1,  # So an empty form causes validation errors.
)


StatePermissionFormSet = forms.inlineformset_factory(
    models.State,
    models.StatePermission,
    extra=1,
    fields=[
        "permission",
        "group",
        "grant_or_deny",
    ],
    fk_name="state",
    form=RemoveHistoricalPermissionsForm,
)


TransitionModelFormSet = forms.modelformset_factory(
    models.Transition,
    extra=0,
    fields=[
        "name",
        "code",
        "target",
    ],
    form=TransitionTargetForm,
    formset=FilteredSelectsModelFormset,
    help_texts={
        "code": _("lowercase with underscores"),
    },
    min_num=1,  # So an empty form causes validation errors.
)


TransitionPermissionFormSet = forms.inlineformset_factory(
    models.Transition,
    models.TransitionPermission,
    extra=1,
    fields=[
        "permission",
    ],
    fk_name="transition",
    form=RemoveHistoricalPermissionsForm,
)


TransitionSourceFormSet = forms.inlineformset_factory(
    models.Transition,
    models.TransitionSource,
    extra=1,
    fields=[
        "source",
        "ignored",
    ],
    help_texts={
        "ignored": _(
            "fast transition will be ignored and not throw an error if attempted from this source state, "
            "which must differ from the target state"
        ),
    },
    fk_name="transition",
    formset=FilteredTransitionSelectsInlineFormset,
)
