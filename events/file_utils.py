import os
import mimetypes
from django.core.exceptions import ValidationError
from django.template.defaultfilters import filesizeformat
from django.utils.deconstruct import deconstructible

@deconstructible
class FileValidator:
    """
    Validator for files, checking the size, extension and mimetype.
    """
    extension_message = "File extension '%(extension)s' is not allowed. Allowed extensions are: '%(allowed_extensions)s'."
    mime_message = "Files of type %(mimetype)s are not allowed."
    max_size_message = 'File size must be under %(max_size)s. Current file size is %(size)s.'
    min_size_message = 'File size must be at least %(min_size)s. Current file size is %(size)s.'

    def __init__(self, *args, **kwargs):
        self.allowed_extensions = kwargs.pop('allowed_extensions', None)
        self.allowed_mimetypes = kwargs.pop('allowed_mimetypes', None)
        self.max_upload_size = kwargs.pop('max_upload_size', 5 * 1024 * 1024)  # 5MB default
        self.min_upload_size = kwargs.pop('min_upload_size', None)

    def __call__(self, data):
        if self.allowed_extensions:
            ext = os.path.splitext(data.name)[1][1:].lower()
            if ext not in self.allowed_extensions:
                raise ValidationError(
                    self.extension_message % {
                        'extension': ext,
                        'allowed_extensions': ', '.join(self.allowed_extensions)
                    }
                )

        if self.allowed_mimetypes:
            # Use filename-based MIME type detection
            file_mime_type, _ = mimetypes.guess_type(data.name)

            if file_mime_type and file_mime_type not in self.allowed_mimetypes:
                raise ValidationError(
                    self.mime_message % {
                        'mimetype': file_mime_type
                    }
                )

        if self.max_upload_size is not None and data.size > self.max_upload_size:
            raise ValidationError(
                self.max_size_message % {
                    'max_size': filesizeformat(self.max_upload_size),
                    'size': filesizeformat(data.size),
                }
            )

        if self.min_upload_size is not None and data.size < self.min_upload_size:
            raise ValidationError(
                self.min_size_message % {
                    'min_size': filesizeformat(self.min_upload_size),
                    'size': filesizeformat(data.size),
                }
            )

    def __eq__(self, other):
        return (
            isinstance(other, FileValidator) and
            self.allowed_extensions == other.allowed_extensions and
            self.allowed_mimetypes == other.allowed_mimetypes and
            self.max_upload_size == other.max_upload_size
        )

# Common validators
image_validator = FileValidator(
    allowed_extensions=['jpg', 'jpeg', 'png', 'gif'],
    allowed_mimetypes=['image/jpeg', 'image/png', 'image/gif'],
    max_upload_size=10*1024*1024  # 10MB
)

document_validator = FileValidator(
    allowed_extensions=['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx'],
    allowed_mimetypes=[
        'application/pdf',
        'application/msword',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'application/vnd.ms-excel',
        'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'application/vnd.ms-powerpoint',
        'application/vnd.openxmlformats-officedocument.presentationml.presentation'
    ],
    max_upload_size=20*1024*1024  # 20MB
)
