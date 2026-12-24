"""VUEDA refuses email addresses with a non-ASCII character before the ``@``."""

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from rest_framework import serializers

from vueda.user.serializers import UserSerializer
from vueda.user.validators import validate_ascii_email_local_part


# Each letter folds onto an ASCII letter in a case-insensitive match, so Django's email validator accepts it.
LOOK_ALIKE_ADDRESSES = (
    pytest.param("\u017fam@domain.invalid", id="long-s"),
    pytest.param("\u212aim@domain.invalid", id="kelvin-sign"),
    pytest.param("\u0131an@domain.invalid", id="dotless-i"),
    pytest.param("\u0130an@domain.invalid", id="capital-i-with-dot"),
)


@pytest.mark.parametrize("address", LOOK_ALIKE_ADDRESSES)
def test_the_validator_refuses_a_look_alike_letter_before_the_at(address):
    with pytest.raises(ValidationError) as raised:
        validate_ascii_email_local_part(address)

    assert raised.value.code == "email_local_part_not_ascii"


@pytest.mark.parametrize(
    "address",
    [
        "sam@domain.invalid",
        "Sam.O'Neil+tag@domain.invalid",
        "sam@d\u00f6main.invalid",
    ],
)
def test_the_validator_accepts_ascii_before_the_at_and_any_domain(address):
    validate_ascii_email_local_part(address)


@pytest.mark.django_db
@pytest.mark.parametrize("address", LOOK_ALIKE_ADDRESSES)
def test_create_user_refuses_a_look_alike_address(address):
    with pytest.raises(ValueError, match="ASCII"):
        get_user_model().objects.create_user(email=address, password="test-pass", name="Look-alike")

    assert not get_user_model().objects.filter(email=address).exists()


@pytest.mark.parametrize("address", LOOK_ALIKE_ADDRESSES)
def test_the_user_serializer_refuses_a_new_look_alike_address(address):
    with pytest.raises(serializers.ValidationError):
        UserSerializer().validate_email(address)


@pytest.mark.django_db
def test_the_user_serializer_keeps_an_unchanged_stored_address():
    user = get_user_model().objects.create_user(email="sam@domain.invalid", password="test-pass", name="Stored")
    get_user_model().objects.filter(pk=user.pk).update(email="\u017fam@domain.invalid")
    user.refresh_from_db()

    assert UserSerializer(instance=user).validate_email(user.email) == user.email


@pytest.mark.django_db
def test_the_user_serializer_keeps_an_unchanged_stored_address_in_a_nested_write():
    user = get_user_model().objects.create_user(email="sam@domain.invalid", password="test-pass", name="Stored")
    get_user_model().objects.filter(pk=user.pk).update(email="\u017fam@domain.invalid")
    user.refresh_from_db()
    # A nested row has no instance. The parent's to_internal_value records the row that it names instead.
    serializer = UserSerializer()
    serializer._link_rule_row = user

    assert serializer.validate_email(user.email) == user.email
