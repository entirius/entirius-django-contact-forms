# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""CONTACT_FORMS_V1_ENABLED turns the v1 submit endpoints off."""

import pytest
from django.test import Client

from django_contact_forms import settings as forms_settings
from django_contact_forms.models import Channel, ContactForm

V1_PATHS = ("contact_form/", "contact_form/question/")


@pytest.fixture
def channel(db):
    return Channel.objects.create(idx="v1-switch", label="v1 switch", admin_email="admin@example.com")


def _post(channel, path):
    return Client().post(f"/api/contact/1/{channel.idx}/{path}", {"email": "visitor@example.com"})


@pytest.mark.django_db
@pytest.mark.parametrize("path", V1_PATHS)
def test_disabled_v1_answers_404_and_stores_nothing(channel, monkeypatch, path):
    monkeypatch.setattr(forms_settings, "CONTACT_FORMS_V1_ENABLED", False)

    assert _post(channel, path).status_code == 404
    assert not ContactForm.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("path", V1_PATHS)
def test_enabled_by_default(channel, path):
    assert _post(channel, path).status_code == 401
