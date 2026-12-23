"""The workflow screens refuse a transition that lists its own target state as a source."""

import re

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.models import Permission
from django.contrib.contenttypes.models import ContentType

from tests.conftest import TEST_PASSWORD
from vueda.workflow import forms
from vueda.workflow.models import State
from vueda.workflow.models import Transition
from vueda.workflow.models import TransitionSource
from vueda.workflow.models import Workflow


TARGET_IS_SOURCE_ERROR = "A transition cannot list its own target state as a source."


@pytest.fixture
def workflow(db):
    """A workflow whose ``approve`` transition goes to ``approved`` from ``draft``, and ignores ``review``."""
    workflow = Workflow.objects.create(
        code="transition_forms",
        name="Transition Forms",
        content_type=ContentType.objects.get_for_model(Group),
    )
    for code in ("draft", "review", "approved", "rejected"):
        State.objects.create(workflow=workflow, code=code, name=code.title())
    approve = Transition.objects.create(
        workflow=workflow, code="approve", name="Approve", target=state(workflow, "approved")
    )
    TransitionSource.objects.create(transition=approve, source=state(workflow, "draft"))
    TransitionSource.objects.create(transition=approve, source=state(workflow, "review"), ignored=True)
    return workflow


@pytest.fixture
def approve(workflow):
    return Transition.objects.get(workflow=workflow, code="approve")


@pytest.fixture
def transition_editor_client(db, client, settings):
    settings.ROOT_URLCONF = "tests.unit.workflow.urls_management"
    user = get_user_model().objects.create_user(
        email="transition-editor@domain.invalid",
        password=TEST_PASSWORD,
        name="Transition Editor",
    )
    user.user_permissions.add(
        Permission.objects.get(content_type__app_label="vueda_workflow", codename="update_transition")
    )
    client.force_login(user)
    return client


def state(workflow, code):
    return State.objects.get(workflow=workflow, code=code)


def choice_codes(field):
    return sorted(field.queryset.values_list("code", flat=True))


def formset_post_data(formset):
    """Return the POST data that the unbound ``formset`` would submit unchanged."""
    data = {}
    for form in (formset.management_form, *formset.forms):
        for name in form.fields:
            value = form[name].value()
            if value is None or value is False:
                continue
            data[form.add_prefix(name)] = "on" if value is True else value
    return data


def transition_page_post_data(transition):
    """Return the POST data that the transition edit page submits when nothing changes."""
    return {
        **formset_post_data(forms.TransitionModelFormSet(queryset=Transition.objects.filter(pk=transition.pk))),
        **formset_post_data(forms.TransitionPermissionFormSet(instance=transition)),
        **formset_post_data(forms.TransitionSourceFormSet(instance=transition)),
    }


def field_errors(response, html_name):
    """Return the error messages that the page shows on the field named ``html_name``."""
    pattern = rf'<ul class="errorlist" id="id_{re.escape(html_name)}_error">(.*?)</ul>'
    match = re.search(pattern, response.content.decode())
    return re.findall(r"<li>(.*?)</li>", match.group(1)) if match else []


def post_transition_page(client, transition, data):
    return client.post(f"/vueda.workflow/edit/transition/{transition.pk}/", data)


def saved_rows(transition):
    transition.refresh_from_db()
    sources = TransitionSource.objects.filter(transition=transition).values_list("source__code", "ignored")
    return transition.target.code, sorted(sources)


def test_target_select_on_the_workflow_page_leaves_out_each_transitions_sources(workflow):
    reject = Transition.objects.create(
        workflow=workflow, code="reject", name="Reject", target=state(workflow, "rejected")
    )
    TransitionSource.objects.create(transition=reject, source=state(workflow, "approved"))

    formset = forms.TransitionFormSet(instance=workflow)

    targets = {form.instance.code: choice_codes(form.fields["target"]) for form in formset.forms}
    assert targets == {
        "approve": ["approved", "rejected"],
        "reject": ["draft", "rejected", "review"],
        "": ["approved", "draft", "rejected", "review"],
    }


def test_target_select_on_the_transition_page_leaves_out_the_transitions_sources(approve):
    formset = forms.TransitionModelFormSet(queryset=Transition.objects.filter(pk=approve.pk))

    assert choice_codes(formset.forms[0].fields["target"]) == ["approved", "rejected"]


def test_source_select_leaves_out_the_target_state(approve):
    formset = forms.TransitionSourceFormSet(instance=approve)

    assert {choice_codes(form.fields["source"]) == ["draft", "rejected", "review"] for form in formset.forms} == {True}


def test_a_target_that_is_a_source_is_refused_and_nothing_is_saved(transition_editor_client, workflow, approve):
    before = saved_rows(approve)
    data = transition_page_post_data(approve)
    data["form-0-target"] = state(workflow, "review").pk

    response = post_transition_page(transition_editor_client, approve, data)

    assert response.status_code == 200  # noqa: PLR2004
    assert field_errors(response, "form-0-target")
    assert saved_rows(approve) == before


@pytest.mark.parametrize("ignored", [False, True])
def test_a_source_that_is_the_target_is_refused_and_nothing_is_saved(
    transition_editor_client, workflow, approve, ignored
):
    before = saved_rows(approve)
    data = transition_page_post_data(approve)
    data["transition_sources-2-source"] = state(workflow, "approved").pk
    if ignored:
        data["transition_sources-2-ignored"] = "on"

    response = post_transition_page(transition_editor_client, approve, data)

    assert response.status_code == 200  # noqa: PLR2004
    assert field_errors(response, "transition_sources-2-source")
    assert saved_rows(approve) == before


def test_a_new_target_and_a_matching_new_source_posted_together_are_refused(
    transition_editor_client, workflow, approve
):
    """Each select allows its half, because each leaves out only what the saved transition holds."""
    before = saved_rows(approve)
    data = transition_page_post_data(approve)
    data["form-0-target"] = state(workflow, "rejected").pk
    data["transition_sources-2-source"] = state(workflow, "rejected").pk

    response = post_transition_page(transition_editor_client, approve, data)

    assert response.status_code == 200  # noqa: PLR2004
    assert field_errors(response, "transition_sources-2-source") == [TARGET_IS_SOURCE_ERROR]
    assert saved_rows(approve) == before


def test_an_ignored_source_that_differs_from_the_target_is_saved(transition_editor_client, workflow, approve):
    data = transition_page_post_data(approve)
    data["transition_sources-2-source"] = state(workflow, "rejected").pk
    data["transition_sources-2-ignored"] = "on"

    response = post_transition_page(transition_editor_client, approve, data)

    assert response.status_code == 302  # noqa: PLR2004
    assert saved_rows(approve) == ("approved", [("draft", False), ("rejected", True), ("review", True)])
