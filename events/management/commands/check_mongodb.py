from django.core.management.base import BaseCommand
from django.conf import settings
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, ConfigurationError

class Command(BaseCommand):
    help = 'Check MongoDB connection status'

    def handle(self, *args, **options):
        self.stdout.write(self.style.SUCCESS('Checking MongoDB connection...'))
        
        try:
            # Get MongoDB connection settings from Django settings
            db_name = settings.DATABASES['default']['NAME']
            db_host = settings.DATABASES['default']['CLIENT']['host']
            db_port = settings.DATABASES['default']['CLIENT'].get('port', 27017)
            
            self.stdout.write(f"Connecting to MongoDB at {db_host}:{db_port}...")
            
            # Try to connect to MongoDB
            client = MongoClient(
                host=db_host,
                port=int(db_port),
                serverSelectionTimeoutMS=5000  # 5 second timeout
            )
            
            # The ismaster command is cheap and does not require auth
            client.admin.command('ismaster')
            
            # If we got here, connection was successful
            self.stdout.write(self.style.SUCCESS('[OK] MongoDB connection successful!'))
            
            # List available databases
            db_list = client.list_database_names()
            self.stdout.write(self.style.SUCCESS('\nAvailable databases:'))
            for db in db_list:
                self.stdout.write(f"- {db}")
            
            # Show collections in the current database
            db = client[db_name]
            collections = db.list_collection_names()
            
            self.stdout.write(self.style.SUCCESS(f'\nCollections in {db_name}:'))
            for collection in collections:
                count = db[collection].count_documents({})
                self.stdout.write(f"- {collection} ({count} documents)")
            
        except ConfigurationError as e:
            self.stdout.write(self.style.ERROR(f'Configuration error: {e}'))
        except ConnectionFailure as e:
            self.stdout.write(self.style.ERROR(f'Failed to connect to MongoDB: {e}'))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f'An error occurred: {e}'))
        finally:
            if 'client' in locals():
                client.close()
