from django.core.management.base import BaseCommand
from django.contrib.sessions.models import Session
from django.contrib.auth import get_user_model
from django.db import connections
from djongo import sql2mongo

class Command(BaseCommand):
    help = 'Clear all sessions from the database and reset user sessions'

    def handle(self, *args, **options):
        # Clear all sessions
        count = Session.objects.count()
        Session.objects.all().delete()
        self.stdout.write(self.style.SUCCESS(f'Successfully cleared {count} sessions'))
        
        # Reset user last_login to ensure clean state
        User = get_user_model()
        
        # Update each user individually to avoid MongoDB driver issues
        updated_count = 0
        for user in User.objects.all():
            user.last_login = None
            user.save(update_fields=['last_login'])
            updated_count += 1
        
        self.stdout.write(self.style.SUCCESS(f'Reset last_login for {updated_count} users'))
