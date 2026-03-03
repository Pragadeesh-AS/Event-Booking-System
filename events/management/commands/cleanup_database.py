import os
import logging
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.conf import settings
from django.db.models import Q, F
from ...models import Event, Booking

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Clean up old data and perform database maintenance tasks'

    def handle(self, *args, **options):
        self.cleanup_events()
        self.cleanup_bookings()
        self.update_event_statuses()
        self.stdout.write(self.style.SUCCESS('Database cleanup completed successfully'))

    def cleanup_events(self):
        """Clean up old events that are past their end date."""
        cutoff_date = timezone.now() - timedelta(days=settings.EVENT_RETENTION_DAYS)
        
        # Delete events that ended long time ago and have no bookings
        deleted, _ = Event.objects.filter(
            Q(end_time__lt=cutoff_date) | 
            (Q(end_time__isnull=True) & Q(date_time__lt=cutoff_date)),
            bookings__isnull=True
        ).delete()
        
        if deleted:
            logger.info(f'Deleted {deleted} old events')

    def cleanup_bookings(self):
        """Clean up old pending bookings."""
        # Cancel pending bookings that are too old
        old_pending = Booking.objects.filter(
            status=Booking.Status.PENDING,
            created_at__lt=timezone.now() - timedelta(hours=settings.BOOKING_EXPIRY_HOURS)
        )
        
        cancelled_count = 0
        for booking in old_pending:
            booking.cancel('Automatically cancelled due to inactivity')
            cancelled_count += 1
        
        if cancelled_count:
            logger.info(f'Cancelled {cancelled_count} expired pending bookings')

    def update_event_statuses(self):
        """Update event statuses based on current time."""
        now = timezone.now()
        
        # Mark past events as completed
        completed = Event.objects.filter(
            Q(end_time__lt=now) | 
            (Q(end_time__isnull=True) & Q(date_time__lt=now)),
            is_published=True
        ).update(is_published=False)
        
        if completed:
            logger.info(f'Marked {completed} past events as completed')
        
        # Update booking statuses for completed events
        Booking.objects.filter(
            event__end_time__lt=now,
            status=Booking.Status.CONFIRMED
        ).update(status=Booking.Status.COMPLETED)
