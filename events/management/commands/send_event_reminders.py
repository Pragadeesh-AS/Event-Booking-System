import logging
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.template.loader import render_to_string
from django.core.mail import send_mass_mail
from django.conf import settings
from ...models import Booking, Event

logger = logging.getLogger(__name__)

class Command(BaseCommand):
    help = 'Send email reminders for upcoming events'
    
    def add_arguments(self, parser):
        parser.add_argument(
            '--days-ahead',
            type=int,
            default=1,
            help='Number of days before the event to send the reminder (default: 1)'
        )
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Run without sending actual emails'
        )
    
    def handle(self, *args, **options):
        days_ahead = options['days_ahead']
        dry_run = options['dry_run']
        
        self.stdout.write(f'Sending reminders for events {days_ahead} day(s) from now...')
        
        # Calculate the target date range
        target_date = timezone.now().date() + timedelta(days=days_ahead)
        start_datetime = timezone.make_aware(timezone.datetime.combine(target_date, timezone.datetime.min.time()))
        end_datetime = timezone.make_aware(timezone.datetime.combine(target_date, timezone.datetime.max.time()))
        
        # Find events happening on the target date
        events = Event.objects.filter(
            date_time__date=target_date,
            is_published=True
        )
        
        if not events.exists():
            self.stdout.write(self.style.WARNING(f'No events found for {target_date}'))
            return
        
        self.stdout.write(f'Found {events.count()} event(s) on {target_date}')
        
        # Prepare email messages
        email_messages = []
        reminder_count = 0
        
        for event in events:
            # Get all confirmed bookings for this event
            bookings = Booking.objects.filter(
                event=event,
                status=Booking.Status.CONFIRMED,
                payment_status=Booking.PaymentStatus.PAID,
                reminder_sent=False
            ).select_related('user')
            
            if not bookings.exists():
                self.stdout.write(f'  No pending reminders for event: {event.title}')
                continue
            
            self.stdout.write(f'  Processing {bookings.count()} booking(s) for event: {event.title}')
            
            for booking in bookings:
                # Prepare email context
                context = {
                    'event': event,
                    'booking': booking,
                    'user': booking.user,
                    'event_date': event.date_time.strftime('%A, %B %d, %Y'),
                    'event_time': event.date_time.strftime('%I:%M %p'),
                    'site_name': getattr(settings, 'SITE_NAME', 'Event Booking System'),
                    'support_email': getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@example.com'),
                }
                
                # Render email content
                subject = f'Reminder: {event.title} is coming up soon!'
                message = render_to_string('emails/event_reminder.txt', context)
                html_message = render_to_string('emails/event_reminder.html', context)
                
                if not dry_run:
                    # Add to email queue
                    email_messages.append((
                        subject,
                        message,
                        settings.DEFAULT_FROM_EMAIL,
                        [booking.user.email],
                        html_message
                    ))
                
                # Mark as reminder sent
                booking.reminder_sent = True
                booking.save(update_fields=['reminder_sent'])
                reminder_count += 1
        
        # Send all emails
        if not dry_run and email_messages:
            try:
                # Split into chunks to avoid hitting email server limits
                chunk_size = 50
                for i in range(0, len(email_messages), chunk_size):
                    chunk = email_messages[i:i + chunk_size]
                    send_mass_mail(
                        [(
                            subject, message, from_email, [to_email],
                            {'html_message': html_message} if html_message else {}
                        ) for subject, message, from_email, to_email, html_message in chunk],
                        fail_silently=False
                    )
                
                self.stdout.write(
                    self.style.SUCCESS(f'Successfully sent {len(email_messages)} reminder(s)')
                )
            except Exception as e:
                logger.error(f'Error sending reminder emails: {str(e)}')
                self.stdout.write(
                    self.style.ERROR(f'Error sending emails: {str(e)}')
                )
        elif dry_run:
            self.stdout.write(
                self.style.SUCCESS(f'[DRY RUN] Would have sent {reminder_count} reminder(s)')
            )
        else:
            self.stdout.write(self.style.WARNING('No reminders to send'))
