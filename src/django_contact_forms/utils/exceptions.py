# This Source Code Form is subject to the terms of the Mozilla Public
# License, v. 2.0. If a copy of the MPL was not distributed with this
# file, You can obtain one at https://mozilla.org/MPL/2.0/.


class JSONTooLargeException(Exception):
    pass


class AttachmentRejected(Exception):
    """An uploaded attachment the submission cannot take; the submission is refused as a whole."""


class AttachmentSizeLimitReached(AttachmentRejected):
    pass


class AttachmentCountLimitReached(AttachmentRejected):
    pass


class AttachmentTypeNotAllowed(AttachmentRejected):
    """The file's extension is not in ``FORMS_ALLOWED_ATTACHMENT_EXTENSIONS`` or its content does not match it."""


class AttachmentsNotAccepted(AttachmentRejected):
    """The channel takes no attachments (``Channel.accepts_attachments`` off)."""
