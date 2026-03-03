from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.utils.translation import gettext_lazy as _
from bson import ObjectId
from djongo.models import ObjectIdField

class CustomUserManager(BaseUserManager):
    def create_user(self, username, email, password=None, **extra_fields):
        if not email:
            raise ValueError('The Email field must be set')
        email = self.normalize_email(email)

        # Handle last_login explicitly
        last_login = extra_fields.pop('last_login', None)

        user = self.model(
            username=username,
            email=email,
            **extra_fields
        )

        if last_login is not None:
            user.last_login = last_login

        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, username, email, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)

        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser must have is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser must have is_superuser=True.')

        return self.create_user(username, email, password, **extra_fields)

class CustomUser(AbstractUser):
    id = ObjectIdField(primary_key=True, default=ObjectId)
    email = models.EmailField(_('email address'), unique=True)

    # Override last_login to make it compatible with MongoDB
    last_login = models.DateTimeField(_('last login'), blank=True, null=True, editable=False)

    # Use custom related_names to avoid clashes with default User model
    groups = models.ManyToManyField(
        'auth.Group',
        verbose_name='groups',
        blank=True,
        help_text='The groups this user belongs to.',
        related_name='customuser_set',
        related_query_name='user',
    )

    user_permissions = models.ManyToManyField(
        'auth.Permission',
        verbose_name='user permissions',
        blank=True,
        help_text='Specific permissions for this user.',
        related_name='customuser_set',
        related_query_name='user',
    )

    objects = CustomUserManager()

    # Override the default update_last_login to prevent the error
    def update_last_login(self, *args, **kwargs):
        # Skip updating last_login to avoid the MongoDB error
        pass

    def __str__(self):
        return self.username

    def get_session_auth_hash(self):
        """
        Return an HMAC of the password field for session authentication.
        Override to handle ObjectId properly.
        """
        import hashlib
        import hmac
        from django.utils.crypto import constant_time_compare

        # Use the string representation of ObjectId for session hash
        key_salt = "django.contrib.auth.models.AbstractBaseUser.get_session_auth_hash"
        return hashlib.sha256((str(self.pk) + self.password + key_salt).encode()).hexdigest()

    def natural_key(self):
        """Return the natural key for this user (username)"""
        return (self.username,)

    def serializable_value(self, field_name):
        """Return a serializable value for the given field"""
        if field_name == 'id' or field_name == 'pk':
            return str(self.pk)
        return super().serializable_value(field_name)

    def save(self, *args, **kwargs):
        # Ensure we have a proper ObjectId
        if not self.pk:
            self.pk = ObjectId()

        # Skip the last_login update in the save method
        if 'update_fields' in kwargs and 'last_login' in kwargs['update_fields']:
            kwargs['update_fields'].remove('last_login')
        super().save(*args, **kwargs)
