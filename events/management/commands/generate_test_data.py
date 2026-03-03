import random
import os
from datetime import timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.conf import settings
from django.contrib.auth import get_user_model
from ...models import Event, Booking, UserProfile
from faker import Faker

fake = Faker()
User = get_user_model()

class Command(BaseCommand):
    help = 'Generate test data for development'

    def add_arguments(self, parser):
        parser.add_argument(
            '--users',
            type=int,
            default=10,
            help='Number of users to create (default: 10)'
        )
        parser.add_argument(
            '--events',
            type=int,
            default=20,
            help='Number of events to create (default: 20)'
        )
        parser.add_argument(
            '--bookings',
            type=int,
            default=50,
            help='Number of bookings to create (default: 50)'
        )
        parser.add_argument(
            '--clear',
            action='store_true',
            help='Clear existing data before generating new data'
        )

    def handle(self, *args, **options):
        if options['clear']:
            self.clear_existing_data()
        
        self.stdout.write('Generating test data...')
        
        # Create admin user if not exists
        admin = self.create_admin_user()
        
        # Create regular users
        users = self.create_users(options['users'])
        
        # Create events
        events = self.create_events(options['events'], users + [admin])
        
        # Create bookings
        self.create_bookings(options['bookings'], users, events)
        
        self.stdout.write(
            self.style.SUCCESS(f'Successfully generated test data')
        )
    
    def clear_existing_data(self):
        self.stdout.write('Clearing existing data...')
        Booking.objects.all().delete()
        Event.objects.all().delete()
        UserProfile.objects.all().delete()
        User.objects.filter(is_superuser=False).delete()
    
    def create_admin_user(self):
        admin_username = 'admin'
        admin_email = 'admin@example.com'
        admin_password = 'admin123'
        
        admin, created = User.objects.get_or_create(
            username=admin_username,
            defaults={
                'email': admin_email,
                'is_staff': True,
                'is_superuser': True
            }
        )
        
        if created:
            admin.set_password(admin_password)
            admin.save()
            self.stdout.write(
                self.style.SUCCESS(f'Created admin user: {admin_username}/{admin_password}')
            )
        
        return admin
    
    def create_users(self, count):
        users = []
        for i in range(count):
            user = User.objects.create_user(
                username=f'user{i+1}',
                email=f'user{i+1}@example.com',
                password='password123',
                first_name=fake.first_name(),
                last_name=fake.last_name()
            )
            
            # Create user profile
            UserProfile.objects.create(
                user=user,
                phone=fake.phone_number()[:15],
                address=fake.address(),
                bio=fake.paragraph()
            )
            
            users.append(user)
        
        self.stdout.write(self.style.SUCCESS(f'Created {len(users)} users'))
        return users
    
    def create_events(self, count, creators):
        categories = [choice[0] for choice in Event.EventCategory.choices]
        events = []
        
        for i in range(count):
            start_date = timezone.now() + timedelta(days=random.randint(-30, 60))
            end_date = start_date + timedelta(hours=random.randint(1, 8))
            
            event = Event.objects.create(
                title=fake.sentence(nb_words=5),
                description='\n\n'.join(fake.paragraphs(nb=3)),
                category=random.choice(categories),
                location=fake.address(),
                date_time=start_date,
                end_time=end_date,
                total_seats=random.randint(10, 200),
                price_per_seat=random.randint(100, 1000) / 10,  # 10.0 to 100.0
                created_by=random.choice(creators),
                is_published=random.choice([True, True, True, False])  # 75% published
            )
            
            # Set available seats (randomly reduce for some events)
            if random.choice([True, False]):
                event.available_seats = max(0, event.total_seats - random.randint(1, event.total_seats // 2))
                event.save(update_fields=['available_seats'])
            
            events.append(event)
        
        self.stdout.write(self.style.SUCCESS(f'Created {len(events)} events'))
        return events
    
    def create_bookings(self, count, users, events):
        status_choices = [choice[0] for choice in Booking.Status.choices]
        payment_status_choices = [choice[0] for choice in Booking.PaymentStatus.choices]
        payment_methods = [choice[0] for choice in Booking.PaymentMethod.choices]
        
        bookings = []
        
        for i in range(count):
            event = random.choice(events)
            user = random.choice(users)
            
            # Don't create more bookings than available seats
            max_tickets = min(event.available_seats, 10) if event.available_seats > 0 else 1
            if max_tickets <= 0:
                continue
                
            num_tickets = random.randint(1, max_tickets)
            total_amount = num_tickets * event.price_per_seat
            
            booking = Booking.objects.create(
                event=event,
                user=user,
                num_tickets=num_tickets,
                total_amount=total_amount,
                status=random.choice(status_choices),
                payment_status=random.choice(payment_status_choices),
                payment_method=random.choice(payment_methods + [None])
            )
            
            # Set payment date if status is paid
            if booking.payment_status == 'paid':
                booking.payment_date = timezone.now() - timedelta(days=random.randint(0, 30))
                booking.save(update_fields=['payment_date'])
            
            # Update event's available seats
            if booking.status != 'cancelled':
                event.available_seats -= num_tickets
                event.save(update_fields=['available_seats'])
            
            bookings.append(booking)
        
        self.stdout.write(self.style.SUCCESS(f'Created {len(bookings)} bookings'))
        return bookings
