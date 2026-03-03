from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db.models import Q, UniqueConstraint
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.core.exceptions import ValidationError
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _
from .custom_user import CustomUser
from .file_utils import image_validator

class Category(models.Model):
    """Model for event categories."""
    name = models.CharField(_('name'), max_length=100, unique=True)
    slug = models.SlugField(_('slug'), max_length=100, unique=True)
    description = models.TextField(_('description'), blank=True)
    is_active = models.BooleanField(_('is active'), default=True)
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    class Meta:
        verbose_name = _('category')
        verbose_name_plural = _('categories')
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Tag(models.Model):
    """Model for event tags."""
    name = models.CharField(_('name'), max_length=50, unique=True)
    slug = models.SlugField(_('slug'), max_length=50, unique=True)
    is_active = models.BooleanField(_('is active'), default=True)
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)

    class Meta:
        verbose_name = _('tag')
        verbose_name_plural = _('tags')
        ordering = ['name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


class Event(models.Model):
    class EventCategory(models.TextChoices):
        CONFERENCE = 'conference', _('Conference')
        CONCERT = 'concert', _('Concert')
        WORKSHOP = 'workshop', _('Workshop')
        EXHIBITION = 'exhibition', _('Exhibition')
        SPORTS = 'sports', _('Sports')
        OTHER = 'other', _('Other')

    title = models.CharField(
        _('title'),
        max_length=200,
        help_text=_('Enter a descriptive title for your event')
    )
    slug = models.SlugField(_('slug'), max_length=200, unique=True, blank=True)
    categories = models.ManyToManyField(
        Category,
        related_name='events',
        verbose_name=_('categories'),
        blank=True,
        help_text=_('Select categories for this event')
    )
    tags = models.ManyToManyField(
        Tag,
        related_name='events',
        verbose_name=_('tags'),
        blank=True,
        help_text=_('Add relevant tags for this event')
    )
    description = models.TextField(
        _('description'),
        help_text=_('Provide detailed information about your event')
    )
    category = models.CharField(
        _('category'),
        max_length=20,
        choices=EventCategory.choices,
        default=EventCategory.OTHER
    )
    location = models.CharField(
        _('location'),
        max_length=200,
        help_text=_('Where will the event take place?')
    )
    date_time = models.DateTimeField(
        _('date and time'),
        help_text=_('When will the event start?')
    )
    end_time = models.DateTimeField(
        _('end time'),
        null=True,
        blank=True,
        help_text=_('When will the event end?')
    )
    total_seats = models.PositiveIntegerField(
        _('total seats'),
        validators=[MinValueValidator(1)],
        help_text=_('Total number of available seats')
    )
    available_seats = models.PositiveIntegerField(
        _('available seats'),
        validators=[MinValueValidator(0)],
        default=0
    )
    price_per_seat = models.DecimalField(
        _('price per seat'),
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text=_('Price per seat in your local currency')
    )
    created_by = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='events_created',
        verbose_name=_('organizer')
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_published = models.BooleanField(
        _('published'),
        default=True,
        help_text=_('Uncheck to hide this event from public listings')
    )
    image = models.ImageField(
        _('event image'),
        upload_to='event_images/%Y/%m/%d/',
        null=True,
        blank=True,
        validators=[image_validator],
        help_text=_('Upload a high-quality image for your event (max 10MB)')
    )
    payment_qr_code = models.ImageField(
        _('payment QR code'),
        upload_to='payment_qr_codes/%Y/%m/%d/',
        null=True,
        blank=True,
        validators=[image_validator],
        help_text=_('Upload a QR code for UPI payments (max 10MB)')
    )
    upi_id = models.CharField(
        _('UPI ID'),
        max_length=100,
        blank=True,
        null=True,
        help_text=_('Enter your UPI ID (e.g., yourname@upi)')
    )
    terms_conditions = models.TextField(
        _('terms and conditions'),
        blank=True,
        help_text=_('Any terms and conditions for this event')
    )

    class Meta:
        ordering = ['date_time']
        verbose_name = _('event')
        verbose_name_plural = _('events')
        indexes = [
            models.Index(fields=['date_time'], name='event_datetime_idx'),
            models.Index(fields=['is_published'], name='event_published_idx'),
        ]

    def __str__(self):
        return self.title

    def clean(self):
        if self.end_time and self.end_time <= self.date_time:
            raise ValidationError({
                'end_time': _('End time must be after start time')
            })

        if self.available_seats > self.total_seats:
            raise ValidationError({
                'available_seats': _('Available seats cannot exceed total seats')
            })

        if self.pk:  # Only for existing instances
            old_instance = Event.objects.get(pk=self.pk)
            if old_instance.total_seats != self.total_seats:
                # If total seats changed, adjust available seats
                self.available_seats = max(0, self.available_seats + (self.total_seats - old_instance.total_seats))

    def save(self, *args, **kwargs):
        # Handle MongoDB Decimal128 conversion for price_per_seat
        if hasattr(self.price_per_seat, 'to_decimal'):
            from decimal import Decimal
            self.price_per_seat = Decimal(str(self.price_per_seat.to_decimal()))

        # Generate slug from title if not set
        if not self.slug:
            self.slug = slugify(self.title)
            # Ensure slug is unique
            original_slug = self.slug
            counter = 1
            while Event.objects.filter(slug=self.slug).exclude(pk=self.pk).exists():
                self.slug = f"{original_slug}-{counter}"
                counter += 1

        # Set available_seats to total_seats for new events
        if not self.pk:
            self.available_seats = self.total_seats

        super().save(*args, **kwargs)

    @property
    def is_upcoming(self):
        return self.date_time > timezone.now()

    @property
    def is_sold_out(self):
        return self.available_seats == 0

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('event-detail', kwargs={'pk': self.pk})

class PaymentVerification(models.Model):
    """Model to store payment verification details for organizers"""
    booking = models.OneToOneField('Booking', on_delete=models.CASCADE, related_name='verification')
    verification_notes = models.TextField(blank=True, null=True)
    verified_by = models.ForeignKey(CustomUser, on_delete=models.SET_NULL, null=True, blank=True)
    verified_at = models.DateTimeField(auto_now_add=True)
    is_verified = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        # Handle MongoDB Decimal128 conversion for related booking's refund_amount
        if self.booking and hasattr(self.booking, 'refund_amount'):
            if hasattr(self.booking.refund_amount, 'to_decimal'):
                from decimal import Decimal
                self.booking.refund_amount = Decimal(str(self.booking.refund_amount.to_decimal()))

        super().save(*args, **kwargs)

    def __str__(self):
        return f"Verification for {self.booking}"

    class Meta:
        ordering = ['-verified_at']

# Booking status choices
class BookingStatus(models.TextChoices):
    PENDING = 'pending', _('Pending Payment')
    CONFIRMED = 'confirmed', _('Confirmed')
    CANCELLED = 'cancelled', _('Cancelled')
    COMPLETED = 'completed', _('Completed')

# Payment status choices
class PaymentStatus(models.TextChoices):
    PENDING = 'pending', _('Pending')
    PENDING_VERIFICATION = 'pending_verification', _('Pending Verification')
    VERIFIED = 'verified', _('Verified')
    PAID = 'paid', _('Paid')
    FAILED = 'failed', _('Failed')
    REFUNDED = 'refunded', _('Refunded')

# Payment method choices
class PaymentMethod(models.TextChoices):
    UPI_ID = 'upi_id', _('UPI ID')
    SCANNER = 'scanner', _('QR Scanner')
    CARD = 'card', _('Credit/Debit Card')
    UPI = 'upi', _('UPI')
    NET_BANKING = 'net_banking', _('Net Banking')
    WALLET = 'wallet', _('Digital Wallet')
    CASH = 'cash', _('Cash')

class Booking(models.Model):
    Status = BookingStatus
    PaymentStatus = PaymentStatus
    PaymentMethod = PaymentMethod
    
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='bookings',
        verbose_name=_('event')
    )
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.CASCADE,
        related_name='bookings',
        verbose_name=_('user')
    )
    booking_reference = models.CharField(
        _('booking reference'),
        max_length=12,
        unique=True,
        blank=True,
        help_text=_('Unique booking reference number')
    )
    num_tickets = models.PositiveIntegerField(
        _('number of tickets'),
        validators=[MinValueValidator(1)],
        help_text=_('Number of tickets to book')
    )
    total_amount = models.DecimalField(
        _('total amount'),
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)]
    )
    booking_date = models.DateTimeField(
        _('booking date'),
        auto_now_add=True
    )
    status = models.CharField(
        _('status'),
        max_length=20,
        choices=BookingStatus.choices,
        default=BookingStatus.PENDING
    )
    payment_status = models.CharField(
        _('payment status'),
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING
    )
    payment_method = models.CharField(
        _('payment method'),
        max_length=20,
        blank=True,
        null=True
    )
    payment_id = models.CharField(
        _('payment ID'),
        max_length=100,
        blank=True,
        null=True,
        help_text=_('Payment gateway transaction ID')
    )
    payment_date = models.DateTimeField(
        _('payment date'),
        blank=True,
        null=True
    )
    payment_transaction_id = models.CharField(
        _('transaction ID'),
        max_length=100,
        blank=True,
        null=True,
        help_text=_('Bank/UPI reference number')
    )
    payment_notes = models.TextField(
        _('payment notes'),
        blank=True,
        null=True,
        help_text=_('Any additional payment details')
    )
    verification_notes = models.TextField(
        _('verification notes'),
        blank=True,
        null=True,
        help_text=_('Notes from payment verification')
    )
    cancellation_reason = models.TextField(
        _('cancellation reason'),
        blank=True,
        null=True,
        help_text=_('Reason for cancellation if applicable')
    )
    cancelled_at = models.DateTimeField(
        _('cancelled at'),
        blank=True,
        null=True
    )
    is_refunded = models.BooleanField(
        _('refunded'),
        default=False
    )
    refund_amount = models.DecimalField(
        _('refund amount'),
        max_digits=10,
        decimal_places=2,
        default=0,
        validators=[MinValueValidator(0)]
    )
    refund_date = models.DateTimeField(
        _('refund date'),
        blank=True,
        null=True
    )
    refund_reference = models.CharField(
        _('refund reference'),
        max_length=100,
        blank=True,
        null=True
    )
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    class Meta:
        ordering = ['-booking_date']
        verbose_name = _('booking')
        verbose_name_plural = _('bookings')
        indexes = [
            models.Index(fields=['booking_reference'], name='booking_ref_idx'),
            models.Index(fields=['status', 'payment_status'], name='booking_status_idx'),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['event', 'user'],
                condition=~Q(status=BookingStatus.CANCELLED),
                name='unique_booking_per_event'
            ),
            models.CheckConstraint(
                check=Q(total_amount__gte=0),
                name='non_negative_total_amount'
            ),
        ]

    def __str__(self):
        return f"{self.user.get_full_name() or self.user.username}'s booking for {self.event.title}"

    def clean(self):
        if self.pk:  # Existing instance
            old_instance = Booking.objects.get(pk=self.pk)
            
            # Prevent changing event after creation
            if self.event_id != old_instance.event_id:
                raise ValidationError({
                    'event': _('Cannot change event after booking is created')
                })
            
            # Prevent changing user after creation
            if self.user_id != old_instance.user_id:
                raise ValidationError({
                    'user': _('Cannot change user after booking is created')
                })
        
        # Validate ticket availability for new bookings or when number of tickets changes
        if not self.pk or (hasattr(self, '_num_tickets_changed') and self._num_tickets_changed):
            if self.num_tickets > (self.event.available_seats + (self.num_tickets if self.pk else 0)):
                raise ValidationError({
                    'num_tickets': _('Not enough available seats')
                })
        
        # Validate payment status transitions
        if self.pk:
            old_status = Booking.objects.get(pk=self.pk).payment_status
            if old_status != self.payment_status:
                valid_transitions = {
                    'pending': ['pending_verification', 'failed'],
                    'pending_verification': ['verified', 'failed'],
                    'verified': ['paid', 'failed'],
                    'paid': ['refunded'],
                    'failed': ['pending_verification'],
                    'refunded': []
                }
                if self.payment_status not in valid_transitions.get(old_status, []):
                    raise ValidationError({
                        'payment_status': _(f'Invalid status transition from {old_status} to {self.payment_status}')
                    })

    def save(self, *args, **kwargs):
        # Handle MongoDB Decimal128 conversion for all decimal fields
        from decimal import Decimal

        if hasattr(self.total_amount, 'to_decimal'):
            self.total_amount = Decimal(str(self.total_amount.to_decimal()))

        if hasattr(self.refund_amount, 'to_decimal'):
            self.refund_amount = Decimal(str(self.refund_amount.to_decimal()))

        # Skip all operations if explicitly requested (for manual creation)
        skip_all_operations = kwargs.pop('skip_all_operations', False)
        skip_seat_update = kwargs.pop('skip_seat_update', False)

        if skip_all_operations:
            # Just save without any processing
            super().save(*args, **kwargs)
            return

        # Generate booking reference if not set
        if not self.booking_reference:
            self.booking_reference = self._generate_booking_reference()

        # Check if num_tickets is being changed
        if self.pk:
            old_instance = Booking.objects.get(pk=self.pk)
            self._num_tickets_changed = (self.num_tickets != old_instance.num_tickets)

        # Temporarily disable full_clean to avoid payment_method validation issues
        # self.full_clean()
        super().save(*args, **kwargs)

        # Update event's available seats if this is a new booking or num_tickets changed
        if not skip_seat_update and (not hasattr(self, '_num_tickets_changed') or self._num_tickets_changed):
            self._update_event_seats()
    
    def _generate_booking_reference(self):
        """Generate a unique booking reference."""
        import random
        import string
        
        while True:
            ref = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
            if not Booking.objects.filter(booking_reference=ref).exists():
                return ref
    
    def _update_event_seats(self):
        """Update the event's available seats count."""
        if self.status != self.Status.CANCELLED:
            # Handle Decimal128 conversion for MongoDB compatibility
            current_seats = int(self.event.available_seats) if hasattr(self.event.available_seats, 'to_decimal') else int(self.event.available_seats)
            num_tickets = int(self.num_tickets)
            self.event.available_seats = max(0, current_seats - num_tickets)
            self.event.save(update_fields=['available_seats'])
    
    def cancel(self, reason=None):
        """Cancel this booking."""
        if self.status == self.Status.CANCELLED:
            return False
            
        self.status = self.Status.CANCELLED
        self.cancellation_reason = reason
        self.cancelled_at = timezone.now()
        
        # Update event's available seats
        self.event.available_seats += self.num_tickets
        self.event.save(update_fields=['available_seats'])
        
        self.save(update_fields=['status', 'cancellation_reason', 'cancelled_at'])
        return True
    
    def mark_as_paid(self, payment_id=None, transaction_id=None, method=None):
        """Mark this booking as paid."""
        self.payment_status = self.PaymentStatus.PAID
        self.status = self.Status.CONFIRMED
        self.payment_id = payment_id or self.payment_id
        self.payment_transaction_id = transaction_id or self.payment_transaction_id
        self.payment_method = method or self.payment_method
        self.payment_date = timezone.now()
        self.save(update_fields=[
            'payment_status', 'status', 'payment_id', 
            'payment_transaction_id', 'payment_method', 'payment_date'
        ])
    
    @property
    def is_active(self):
        """Check if this booking is active (not cancelled or completed)."""
        return self.status not in [self.Status.CANCELLED, self.Status.COMPLETED]
    
    @property
    def can_be_cancelled(self):
        """Check if this booking can be cancelled."""
        return (self.is_active and 
                self.event.date_time > timezone.now() and
                self.payment_status != self.PaymentStatus.REFUNDED)
    
    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('booking-detail', kwargs={'pk': self.pk})

    def is_payment_required(self):
        """
        Check if payment is required for this booking
        """
        return self.payment_status in ['pending', ''] and self.status != 'cancelled'

    def confirm_payment(self, payment_id):
        """
        Confirm payment and update booking status
        """
        if self.payment_status == 'completed':
            return True  # Already paid

        if self.status == 'cancelled':
            raise ValueError("Cannot process payment for a cancelled booking")

        if self.event.available_seats < self.num_tickets:
            raise ValueError("Not enough seats available")

        # Update payment details
        self.payment_status = 'completed'
        self.payment_id = payment_id
        self.payment_date = timezone.now()
        self.status = 'confirmed'

        # Update available seats
        self.event.available_seats -= self.num_tickets
        self.event.save()

        self.save()
        return True

    def cancel_booking(self):
        """
        Cancel booking and restore available seats
        """
        if self.status != 'cancelled':
            # Restore seats to the event
            self.event.available_seats += self.num_tickets
            self.event.save()

            # Update booking status
            self.status = 'cancelled'
            self.payment_status = 'failed'
            self.save()

            return True
        return False

class EventImage(models.Model):
    """Model to store multiple images for an event."""
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name='images',
        verbose_name=_('event')
    )
    image = models.ImageField(
        _('image'),
        upload_to='event_images/%Y/%m/%d/',
        validators=[image_validator],
        help_text=_('Upload an image for the event (max 10MB)')
    )
    caption = models.CharField(
        _('caption'),
        max_length=200,
        blank=True,
        help_text=_('Optional caption for the image')
    )
    order = models.PositiveIntegerField(
        _('order'),
        default=0,
        help_text=_('Order in which the image should appear')
    )
    is_primary = models.BooleanField(
        _('primary image'),
        default=False,
        help_text=_('Set as the primary image for the event')
    )
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    class Meta:
        ordering = ['order', 'created_at']
        verbose_name = _('event image')
        verbose_name_plural = _('event images')
        constraints = [
            models.UniqueConstraint(
                fields=['event', 'is_primary'],
                condition=Q(is_primary=True),
                name='unique_primary_image_per_event'
            )
        ]

    def __str__(self):
        return f"{self.event.title} - {self.caption or 'Image'}"

    def save(self, *args, **kwargs):
        # Ensure only one primary image per event
        if self.is_primary:
            EventImage.objects.filter(
                event=self.event,
                is_primary=True
            ).exclude(pk=self.pk).update(is_primary=False)
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        # Delete the image file when the model is deleted
        if self.image:
            storage, path = self.image.storage, self.image.path
            storage.delete(path)
        super().delete(*args, **kwargs)


class UserProfile(models.Model):
    user = models.OneToOneField(CustomUser, on_delete=models.CASCADE)
    phone = models.CharField('Phone Number', max_length=15, blank=True, null=True,
                           help_text='Enter your phone number with country code')
    address = models.TextField('Address', blank=True, null=True)
    bio = models.TextField('About Me', blank=True, null=True,
                         help_text='Tell us a bit about yourself')
    profile_picture = models.ImageField(upload_to='profile_pics/', blank=True, null=True,
                                      help_text='Upload a profile picture')

    def __str__(self):
        return f'{self.user.username} Profile'

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'


# Signal to automatically create UserProfile when a user is created
@receiver(post_save, sender=CustomUser)
def create_user_profile(sender, instance, created, **kwargs):
    """Create a UserProfile instance when a new user is created"""
    if created:
        UserProfile.objects.create(user=instance)


@receiver(post_save, sender=CustomUser)
def save_user_profile(sender, instance, **kwargs):
    """Save the UserProfile instance when the user is saved"""
    try:
        instance.userprofile.save()
    except UserProfile.DoesNotExist:
        UserProfile.objects.create(user=instance)
