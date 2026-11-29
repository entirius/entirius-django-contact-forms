# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.

"""Checks on the files of a submission, run before anything is stored."""

import os
import re

from django.core.files.uploadedfile import UploadedFile

from django_contact_forms import settings
from django_contact_forms.models import Channel
from django_contact_forms.utils.exceptions import (
    AttachmentCountLimitReached,
    AttachmentSizeLimitReached,
    AttachmentsNotAccepted,
    AttachmentTypeNotAllowed,
)

_ZIP = rb"PK\x03\x04"  # docx, xlsx, odt, ods
_OLE = rb"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"  # doc, xls
_JPEG = rb"\xff\xd8\xff"
_PATTERNS = {
    "pdf": rb"%PDF-",
    "jpg": _JPEG,
    "jpeg": _JPEG,
    "png": rb"\x89PNG\r\n\x1a\n",
    "gif": rb"GIF8[79]a",
    "webp": rb"RIFF.{4}WEBP",
    "doc": _OLE,
    "xls": _OLE,
    "docx": _ZIP,
    "xlsx": _ZIP,
    "odt": _ZIP,
    "ods": _ZIP,
}
# What a file of this type starts with. An allowed extension without an entry is checked by its name only.
_SIGNATURES = {extension: re.compile(pattern, re.DOTALL) for extension, pattern in _PATTERNS.items()}
_HEAD_BYTES = 16


def validate_attachments(*, channel: Channel, files: list[UploadedFile]) -> None:
    """Raise an ``AttachmentRejected`` subclass for the first rule the files break: channel, count, size, type."""
    if not files:
        return
    if not channel.accepts_attachments:
        raise AttachmentsNotAccepted(f"Channel {channel.idx} does not accept attachments.")
    if len(files) > settings.FORMS_MAX_ATTACHMENT_COUNT:
        raise AttachmentCountLimitReached(f"Maximum count is {settings.FORMS_MAX_ATTACHMENT_COUNT}.")
    if sum(file.size for file in files) / 1024 / 1024 > settings.FORMS_MAX_ATTACHMENT_MB_SIZE:
        raise AttachmentSizeLimitReached(f"Maximum size is {settings.FORMS_MAX_ATTACHMENT_MB_SIZE} MB.")
    for file in files:
        _check_type(file)


def _check_type(file: UploadedFile) -> None:
    extension = os.path.splitext(file.name or "")[1].lstrip(".").lower()
    if extension not in settings.FORMS_ALLOWED_ATTACHMENT_EXTENSIONS:
        raise AttachmentTypeNotAllowed(f"File type '{extension}' is not allowed.")
    signature = _SIGNATURES.get(extension)
    if signature and not _starts_with(file, signature):
        raise AttachmentTypeNotAllowed(f"File content does not match type '{extension}'.")


def _starts_with(file: UploadedFile, signature: re.Pattern[bytes]) -> bool:
    file.seek(0)
    head = file.read(_HEAD_BYTES)
    file.seek(0)
    return signature.match(head) is not None
