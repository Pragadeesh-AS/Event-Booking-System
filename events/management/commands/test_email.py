from django.core.management.base import BaseCommand
from django.contrib.auth import get_user_model
from events.models import Event, Booking
from events.notifications import send_payment_notification
from datetime import datetime, timedelta

User = get_user_model()

class Command(BaseCommand):
    help = 'Test the email notification system'

    def handle(self, *args, **options):
        # Create a test user if it doesn't exist
        user, created = User.objects.get_or_create(
            username='testuser',
            defaults={
                'email': 'test@example.com',
                'password': 'testpass123',
                'is_active': True
            }
        )
        
        # Create a test event if it doesn't exist
        event, created = Event.objects.get_or_create(
            title='Test Event',
            defaults={
                'description': 'This is a test event',
                'location': 'Test Location',
                'date_time': datetime.now() + timedelta(days=7),
                'total_seats': 100,
                'available_seats': 100,
                'price_per_seat': 10.00,
                'created_by': user,
                'upi_id': 'test@upi',
            }
        )
        
        # Create a test booking if it doesn't exist
        booking, created = Booking.objects.get_or_create(
            event=event,
            user=user,
            defaults={
                'num_tickets': 2,
                'total_amount': 20.00,
                'status': 'pending',
                'payment_status': 'pending_verification',
            }
        )
        
        # Send test notification
        self.stdout.write(self.style.SUCCESS('Sending test email notification...'))
        try:
            success = send_payment_notification(booking)
            if success:
                self.stdout.write(self.style.SUCCESS('Test email sent successfully!'))
            else:
                self.stdout.write(self.style.ERROR('Failed to send test email'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'Error sending test email: {str(e)}'))
