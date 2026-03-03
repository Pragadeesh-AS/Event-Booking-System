import logging
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.template.loader import render_to_string
from django.core.mail import send_mail
from django.conf import settings
from ...models import Booking

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = 'Send payment reminders for pending bookings'

    def handle(self, *args, **options):
        self.stdout.write('Sending payment reminders...')
        
        # Find bookings that are pending payment for more than 1 hour
        one_hour_ago = timezone.now() - timedelta(hours=1)
        pending_bookings = Booking.objects.filter(
            status=Booking.Status.PENDING,
            payment_status=Booking.PaymentStatus.PENDING,
            created_at__lte=one_hour_ago,
            reminder_sent=False
        )
        
        sent_count = 0
        for booking in pending_bookings:
            try:
                self.send_reminder(booking)
                booking.reminder_sent = True
                booking.save(update_fields=['reminder_sent'])
                sent_count += 1
                logger.info(f'Sent payment reminder for booking {booking.booking_reference}')
            except Exception as e:
                logger.error(f'Error sending reminder for booking {booking.booking_reference}: {str(e)}')
        
        self.stdout.write(self.style.SUCCESS(f'Sent {sent_count} payment reminders'))
    
    def send_reminder(self, booking):
        """Send a payment reminder email for the given booking."""
        subject = f'Reminder: Complete Your Payment for {booking.event.title}'
        
        context = {
            'booking': booking,
            'event': booking.event,
            'user': booking.user,
            'payment_url': f'{settings.SITE_URL}/bookings/{booking.booking_reference}/pay/'
        }
        
        # Render email content
        text_content = render_to_string('emails/payment_reminder.txt', context)
        html_content = render_to_string('emails/payment_reminder.html', context)
        
        # Send email
        send_mail(
            subject=subject,
            message=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[booking.user.email],
            html_message=html_content,
            fail_silently=False
        )
