from django.db.models.signals import pre_save, post_save, pre_delete, m2m_changed
from django.dispatch import receiver
from django.utils import timezone
from django.db import transaction
from django.db.models import F, Q, Max
from django.db import models
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from .models import Event, Booking, PaymentVerification, EventImage, Category, Tag
import logging
import os
from datetime import timedelta

logger = logging.getLogger(__name__)


@receiver(pre_save, sender=Event)
def pre_save_event(sender, instance, **kwargs):
    """Handle pre-save operations for Event model."""
    if not instance.pk:  # New event
        instance.available_seats = instance.total_seats
    else:
        # If updating an existing event, check if total_seats changed
        try:
            old_instance = Event.objects.get(pk=instance.pk)
            if old_instance.total_seats != instance.total_seats:
                # Adjust available seats
                instance.available_seats = max(0, instance.available_seats + 
                                             (instance.total_seats - old_instance.total_seats))
        except Event.DoesNotExist:
            pass


@receiver(pre_save, sender=Booking)
def pre_save_booking(sender, instance, **kwargs):
    """Handle pre-save operations for Booking model."""
    if not instance.pk:  # New booking
        # Set initial total amount - handle MongoDB Decimal128
        price_per_seat = instance.event.price_per_seat
        if hasattr(price_per_seat, 'to_decimal'):
            price_per_seat = float(price_per_seat.to_decimal())
        else:
            price_per_seat = float(price_per_seat)
        instance.total_amount = instance.num_tickets * price_per_seat
    else:
        # Handle updates to existing booking
        try:
            old_instance = Booking.objects.get(pk=instance.pk)
            
            # If number of tickets changed, update total amount and adjust event's available seats
            if old_instance.num_tickets != instance.num_tickets:
                # Handle MongoDB Decimal128 for price calculation
                price_per_seat = instance.event.price_per_seat
                if hasattr(price_per_seat, 'to_decimal'):
                    price_per_seat = float(price_per_seat.to_decimal())
                else:
                    price_per_seat = float(price_per_seat)
                instance.total_amount = instance.num_tickets * price_per_seat
                
                # Adjust event's available seats
                seat_diff = old_instance.num_tickets - instance.num_tickets
                instance.event.available_seats = max(0, instance.event.available_seats + seat_diff)
                instance.event.save(update_fields=['available_seats'])
                
        except Booking.DoesNotExist:
            pass


@receiver(post_save, sender=Booking)
def post_save_booking(sender, instance, created, **kwargs):
    """Handle post-save operations for Booking model."""
    if created:
        # Decrease available seats for the event
        instance.event.available_seats = max(0, instance.event.available_seats - instance.num_tickets)
        instance.event.save(update_fields=['available_seats'])
        
        # Log the booking creation
        logger.info(f'New booking created: {instance}')


@receiver(pre_delete, sender=Booking)
def pre_delete_booking(sender, instance, **kwargs):
    """Handle pre-delete operations for Booking model."""
    # Return the seats to the event if booking is not cancelled
    if instance.status != instance.Status.CANCELLED:
        instance.event.available_seats = min(
            instance.event.total_seats,
            instance.event.available_seats + instance.num_tickets
        )
        instance.event.save(update_fields=['available_seats'])


@receiver(post_save, sender=PaymentVerification)
def post_save_payment_verification(sender, instance, created, **kwargs):
    """Handle post-save operations for PaymentVerification model."""
    if created and instance.is_verified:
        # Update the associated booking status
        instance.booking.payment_status = instance.booking.PaymentStatus.VERIFIED
        instance.booking.save(update_fields=['payment_status'])
        
        # Log the verification
        logger.info(f'Payment verified for booking {instance.booking_id} by {instance.verified_by}')


@receiver(m2m_changed, sender=Event.categories.through)
def update_event_categories(sender, instance, action, reverse, model, pk_set, **kwargs):
    """Handle changes to event categories."""
    if action in ['post_add', 'post_remove', 'post_clear']:
        # Update the category's event count
        if reverse:
            categories = Category.objects.filter(pk__in=pk_set) if pk_set else []
        else:
            categories = instance.categories.all()
        
        for category in categories:
            category.event_count = category.events.count()
            category.save(update_fields=['event_count', 'updated_at'])


@receiver(m2m_changed, sender=Event.tags.through)
def update_event_tags(sender, instance, action, reverse, model, pk_set, **kwargs):
    """Handle changes to event tags."""
    if action in ['post_add', 'post_remove', 'post_clear']:
        # Update the tag's event count
        if reverse:
            tags = Tag.objects.filter(pk__in=pk_set) if pk_set else []
        else:
            tags = instance.tags.all()
        
        for tag in tags:
            tag.event_count = tag.events.count()
            tag.save(update_fields=['event_count', 'updated_at'])


@receiver(post_save, sender=Event)
def handle_event_publish(sender, instance, created, **kwargs):
    """Handle actions when an event is published or unpublished."""
    if not created:
        if instance.is_published:
            # Event was just published
            logger.info(f'Event published: {instance.title} (ID: {instance.id})')

            # Send notifications to subscribers if needed
            # This is a placeholder - implement notification logic as needed
            # send_event_published_notification(instance)
        else:
            # Event was unpublished
            logger.info(f'Event unpublished: {instance.title} (ID: {instance.id})')


@receiver(post_save, sender=Booking)
def send_booking_confirmation(sender, instance, created, **kwargs):
    """Send booking confirmation email."""
    if created and instance.status == Booking.Status.CONFIRMED:
        try:
            subject = f'Booking Confirmation: {instance.event.title}'
            context = {
                'booking': instance,
                'event': instance.event,
                'user': instance.user,
                'site_name': getattr(settings, 'SITE_NAME', 'Event Booking System'),
                'support_email': getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@example.com'),
            }
            
            message = render_to_string('emails/booking_confirmation.txt', context)
            html_message = render_to_string('emails/booking_confirmation.html', context)
            
            send_mail(
                subject=subject,
                message=message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[instance.user.email],
                html_message=html_message,
                fail_silently=False,
            )
            
            logger.info(f'Sent booking confirmation for booking {instance.id} to {instance.user.email}')
            
        except Exception as e:
            logger.error(f'Error sending booking confirmation email: {str(e)}')


@receiver(pre_save, sender=EventImage)
def update_event_image_ordering(sender, instance, **kwargs):
    """Set the order for new event images."""
    if not instance.pk and not instance.order:
        # Get the highest order number for this event's images and add 1
        max_order = EventImage.objects.filter(event=instance.event).aggregate(
            Max('order')
        )['order__max'] or 0
        instance.order = max_order + 1


@receiver(pre_delete, sender=EventImage)
def delete_event_image_file(sender, instance, **kwargs):
    """Delete the image file when an EventImage is deleted."""
    if instance.image:
        # Delete the file from storage
        if os.path.isfile(instance.image.path):
            try:
                os.remove(instance.image.path)
            except (OSError, Exception) as e:
                logger.error(f'Error deleting image file {instance.image.path}: {str(e)}')


# Connect signals
def ready():
    # This prevents signals from being registered multiple times in tests
    from django.apps import apps
    if not apps.ready:
        import events.signals  # noqa
