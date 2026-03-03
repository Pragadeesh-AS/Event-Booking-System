from django.core.management.base import BaseCommand
from events.models import CustomUser, UserProfile


class Command(BaseCommand):
    help = 'Create UserProfile instances for users who do not have them'

    def handle(self, *args, **options):
        users_without_profiles = CustomUser.objects.filter(userprofile__isnull=True)
        created_count = 0
        
        for user in users_without_profiles:
            UserProfile.objects.create(user=user)
            created_count += 1
            self.stdout.write(f"Created profile for user: {user.username}")
        
        if created_count > 0:
            self.stdout.write(
                self.style.SUCCESS(f'Successfully created {created_count} user profiles')
            )
        else:
            self.stdout.write(
                self.style.SUCCESS('All users already have profiles')
            )
