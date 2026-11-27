# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Attachment rules: checked before the submission is stored, on the v2 and the v1 submit path."""

import io
from unittest.mock import patch

import pytest
from rest_framework.test import APIClient

from django_contact_forms.models import ContactForm, ContactFormAttachment
from tests.factories import APIKeyFactory, ChannelFactory

PDF = b"%PDF-1.7\n%test\n"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF"
GIF = b"GIF89a\x01\x00\x01\x00"
WEBP = b"RIFF\x24\x00\x00\x00WEBPVP8 "
DOCX = b"PK\x03\x04\x14\x00\x06\x00"
DOC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1\x00\x00"
MARKUP = b"<html><body>hi</body></html>"

_V2_DISPATCH = "django_contact_forms.api.public.views.notification_service.dispatch_email"
_V1_SEND = "django_contact_forms.views.views.send_contact_form_email"


@pytest.fixture
def channel(db):
    return ChannelFactory(idx="files-channel", label="Files Channel")


@pytest.fixture
def client(channel):
    client = APIClient()
    client.credentials(HTTP_X_API_KEY=APIKeyFactory(channel=channel).key)
    return client


@pytest.fixture(autouse=True)
def _clear_throttle_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


def _file(name: str, content: bytes) -> io.BytesIO:
    upload = io.BytesIO(content)
    upload.name = name
    return upload


def _v2_submit(client, channel, *files):
    data = {"email": "visitor@example.com", "body": '{"message": "hi"}'}
    data.update({f"file{i}": upload for i, upload in enumerate(files)})
    with patch(_V2_DISPATCH) as dispatch:
        response = client.post(f"/api/contact-forms/v2/{channel.idx}/submit/", data, format="multipart")
    return response, dispatch


def _v1_submit(client, channel, *files):
    data = {"email": "visitor@example.com"}
    data.update({f"file{i}": upload for i, upload in enumerate(files)})
    with patch(_V1_SEND) as send:
        response = client.post(f"/api/contact/1/{channel.idx}/contact_form/", data, format="multipart")
    return response, send


REFUSED = [
    pytest.param([("notes.html", b"<html></html>")], "type", id="type-not-listed"),
    pytest.param([("image.svg", b"<svg/>")], "type", id="svg"),
    pytest.param([("README", PDF)], "type", id="no-extension"),
    pytest.param([("photo.html.jpg", MARKUP)], "type", id="double-extension-content-mismatch"),
    pytest.param([("photo.png", JPEG)], "type", id="signature-of-another-type"),
    pytest.param([("sheet.xlsx", PDF)], "type", id="office-signature-mismatch"),
    pytest.param([("a.pdf", PDF), ("b.bin", b"\x00\x01")], "type", id="one-bad-file-refuses-all"),
    pytest.param([(f"{i}.pdf", PDF) for i in range(4)], "count", id="over-count"),
]


@pytest.mark.django_db
class TestV2Submit:
    @pytest.mark.parametrize(("files", "reason"), REFUSED)
    def test_refused_file_stores_nothing_and_sends_nothing(self, client, channel, files, reason):
        response, dispatch = _v2_submit(client, channel, *(_file(name, data) for name, data in files))

        assert response.status_code == 400
        assert reason in response.json()["detail"].lower()
        assert not ContactForm.objects.exists()
        assert not ContactFormAttachment.objects.exists()
        dispatch.assert_not_called()

    def test_type_refusal_names_the_allowed_types(self, client, channel):
        response, _ = _v2_submit(client, channel, _file("notes.html", b"<html></html>"))

        assert "Allowed types:" in response.json()["detail"]
        assert "pdf" in response.json()["detail"]

    @pytest.mark.parametrize(
        ("name", "content"),
        [
            ("offer.pdf", PDF),
            ("photo.PNG", PNG),
            ("scan.jpeg", JPEG),
            ("anim.gif", GIF),
            ("pic.webp", WEBP),
            ("brief.docx", DOCX),
            ("old.doc", DOC),
            ("list.csv", b"a,b\n1,2\n"),
            ("phone.heic", b"\x00\x00\x00\x18ftypheic"),
        ],
    )
    def test_allowed_file_is_stored(self, client, channel, name, content):
        response, dispatch = _v2_submit(client, channel, _file(name, content))

        assert response.status_code == 201
        attachment = ContactFormAttachment.objects.get()
        assert attachment.attachment.read() == content
        dispatch.assert_called_once()

    def test_channel_without_attachments_refuses_any_file(self, client, channel):
        channel.accepts_attachments = False
        channel.save()

        response, dispatch = _v2_submit(client, channel, _file("offer.pdf", PDF))

        assert response.status_code == 400
        assert response.json()["detail"] == "This form does not accept attachments."
        assert not ContactForm.objects.exists()
        dispatch.assert_not_called()

    def test_channel_without_attachments_takes_a_submission_without_files(self, client, channel):
        channel.accepts_attachments = False
        channel.save()

        response, _ = _v2_submit(client, channel)

        assert response.status_code == 201

    def test_size_limit_refuses_before_storing(self, client, channel, monkeypatch):
        monkeypatch.setattr("django_contact_forms.settings.FORMS_MAX_ATTACHMENT_MB_SIZE", 0)

        response, dispatch = _v2_submit(client, channel, _file("offer.pdf", PDF))

        assert response.status_code == 400
        assert not ContactForm.objects.exists()
        dispatch.assert_not_called()

    def test_allowed_types_come_from_the_setting(self, client, channel, monkeypatch):
        monkeypatch.setattr("django_contact_forms.settings.FORMS_ALLOWED_ATTACHMENT_EXTENSIONS", frozenset({"txt"}))

        assert _v2_submit(client, channel, _file("offer.pdf", PDF))[0].status_code == 400
        assert _v2_submit(client, channel, _file("notes.TXT", b"hello"))[0].status_code == 201


@pytest.mark.django_db
class TestV1Submit:
    @pytest.mark.parametrize(("files", "reason"), REFUSED)
    def test_refused_file_stores_nothing_and_sends_nothing(self, client, channel, files, reason):
        response, send = _v1_submit(client, channel, *(_file(name, data) for name, data in files))

        assert response.status_code == 400
        assert not ContactForm.objects.exists()
        assert not ContactFormAttachment.objects.exists()
        send.assert_not_called()

    def test_channel_without_attachments_refuses_any_file(self, client, channel):
        channel.accepts_attachments = False
        channel.save()

        response, send = _v1_submit(client, channel, _file("offer.pdf", PDF))

        assert response.status_code == 400
        assert not ContactForm.objects.exists()
        send.assert_not_called()

    def test_allowed_file_is_stored(self, client, channel):
        response, send = _v1_submit(client, channel, _file("offer.pdf", PDF))

        assert response.status_code == 200
        assert ContactFormAttachment.objects.count() == 1
        send.assert_called_once()
