import pymongo
from django.core.management.base import BaseCommand
from django.conf import settings
from pymongo import MongoClient
import os

class Command(BaseCommand):
    help = 'Clear all data from the database except superusers'

    def handle(self, *args, **options):
        # Get MongoDB connection settings from Django settings
        db_name = settings.DATABASES['default']['NAME']
        db_host = settings.DATABASES['default']['CLIENT']['host']
        db_port = settings.DATABASES['default']['CLIENT']['port']
        
        try:
            # Connect to MongoDB
            client = MongoClient(host=db_host, port=db_port)
            db = client[db_name]
            
            # Delete all documents from each collection
            collections = [
                'events_booking',
                'events_event',
                'events_userprofile',
                'auth_user',
                'django_session',
                'django_migrations',
                'django_admin_log',
                'django_content_type',
                'auth_permission',
                'auth_group',
                'auth_group_permissions',
                'auth_user_groups',
                'auth_user_user_permissions',
            ]
            
            for collection in collections:
                try:
                    count = db[collection].count_documents({})
                    if count > 0:
                        db[collection].delete_many({})
                        self.stdout.write(self.style.SUCCESS(f'Successfully deleted {count} documents from {collection}'))
                except Exception as e:
                    self.stdout.write(self.style.WARNING(f'Could not clear collection {collection}: {str(e)}'))
            
            # For auth_user, we'll keep superusers
            try:
                user_count = db.auth_user.count_documents({"is_superuser": False})
                if user_count > 0:
                    db.auth_user.delete_many({"is_superuser": False})
                    self.stdout.write(self.style.SUCCESS(f'Successfully deleted {user_count} regular users'))
            except Exception as e:
                self.stdout.write(self.style.WARNING(f'Could not clear regular users: {str(e)}'))
            
            self.stdout.write(self.style.SUCCESS('Successfully cleared all data from the database'))
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'Error connecting to MongoDB: {str(e)}'))
            return
        finally:
            # Ensure the client is closed
            if 'client' in locals() and client:
                client.close()
