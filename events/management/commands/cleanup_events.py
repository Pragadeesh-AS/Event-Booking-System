import os
import logging
from datetime import datetime, timedelta
from django.core.management.base import BaseCommand
from django.conf import settings
from django.utils import timezone
from ...models import Event, Booking, EventImage

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Clean up old events and related data'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=90,
            help='Number of days after which to archive events (default: 90)'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Run without making any changes'
        )
    
    def handle(self, *args, **options):
        days = options['days']
        dry_run = options['dry_run']
        cutoff_date = timezone.now() - timedelta(days=days)
        
        self.stdout.write(f'Cleaning up events older than {days} days (before {cutoff_date.date()})...')
        
        # Find events that ended before the cutoff date
        old_events = Event.objects.filter(end_date__lt=cutoff_date, is_archived=False)
        
        if not old_events.exists():
            self.stdout.write(self.style.SUCCESS('No old events found to clean up'))
            return
        
        self.stdout.write(f'Found {old_events.count()} event(s) to archive')
        
        # Process each event
        for event in old_events:
            self.stdout.write(f'\nProcessing event: {event.title} (ID: {event.id}, End Date: {event.end_date})')
            
            # Archive the event
            if not dry_run:
                event.is_archived = True
                event.save(update_fields=['is_archived', 'updated_at'])
                self.stdout.write(self.style.SUCCESS(f'  → Archived event: {event.title}'))
            else:
                self.stdout.write(f'  [DRY RUN] Would archive event: {event.title}')
            
            # Clean up related data
            self.cleanup_event_data(event, dry_run)
    
    def cleanup_event_data(self, event, dry_run):
        """Clean up data related to an event."""
        # 1. Clean up bookings
        bookings = Booking.objects.filter(event=event)
        self.stdout.write(f'  Found {bookings.count()} booking(s) for this event')
        
        # 2. Clean up event images
        try:
            event_images = EventImage.objects.filter(event=event)
            image_count = event_images.count()
            
            if not dry_run and image_count > 0:
                # Delete image files from storage
                for img in event_images:
                    try:
                        if img.image:
                            if os.path.isfile(img.image.path):
                                os.remove(img.image.path)
                    except Exception as e:
                        logger.error(f'Error deleting image file {img.image.path}: {str(e)}')
                
                # Delete database records
                deleted_count, _ = event_images.delete()
                self.stdout.write(self.style.SUCCESS(f'  → Deleted {deleted_count} image(s)'))
            elif image_count > 0:
                self.stdout.write(f'  [DRY RUN] Would delete {image_count} image(s)')
                
        except Exception as e:
            logger.error(f'Error cleaning up event images for event {event.id}: {str(e)}')
            self.stdout.write(self.style.ERROR(f'  Error cleaning up images: {str(e)}'))
        
        # 3. Clean up event directory if it exists
        try:
            event_media_path = os.path.join(settings.MEDIA_ROOT, 'events', str(event.id))
            if os.path.exists(event_media_path):
                if not dry_run:
                    import shutil
                    shutil.rmtree(event_media_path)
                    self.stdout.write(self.style.SUCCESS(f'  → Deleted event directory: {event_media_path}'))
                else:
                    self.stdout.write(f'  [DRY RUN] Would delete event directory: {event_media_path}')
        except Exception as e:
            logger.error(f'Error deleting event directory {event_media_path}: {str(e)}')
            self.stdout.write(self.style.ERROR(f'  Error deleting event directory: {str(e)}'))
        
        self.stdout.write(self.style.SUCCESS(f'  → Cleanup complete for event: {event.title}'))
