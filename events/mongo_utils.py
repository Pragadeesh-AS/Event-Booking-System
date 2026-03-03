"""
MongoDB utilities and configurations for the Event Booking System
"""
from pymongo import MongoClient
from pymongo.errors import ConnectionFailure, OperationFailure
from bson import ObjectId
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

def get_mongodb_connection():
    """
    Returns a MongoDB database connection using settings from Django settings.
    
    Returns:
        pymongo.database.Database: MongoDB database instance
        
    Raises:
        ConnectionFailure: If connection to MongoDB fails
    """
    try:
        db_config = settings.DATABASES['default']
        client = MongoClient(
            host=db_config['CLIENT']['host'],
            port=db_config['CLIENT']['port'],
            username=db_config['CLIENT'].get('username', ''),
            password=db_config['CLIENT'].get('password', ''),
            authSource=db_config['CLIENT'].get('authSource', 'admin'),
            authMechanism=db_config['CLIENT'].get('authMechanism', 'SCRAM-SHA-1'),
            serverSelectionTimeoutMS=5000,  # 5 second timeout
            socketTimeoutMS=30000,  # 30 second socket timeout
            connectTimeoutMS=10000,  # 10 second connection timeout
            retryWrites=True,
            w='majority'
        )
        
        # Force connection to check if it's working
        client.server_info()
        return client[db_config['NAME']]
        
    except KeyError as e:
        raise ImproperlyConfigured(f"Missing required MongoDB setting: {e}")
    except ConnectionFailure as e:
        raise ConnectionFailure(f"Failed to connect to MongoDB: {e}")
    except Exception as e:
        raise Exception(f"Unexpected error connecting to MongoDB: {e}")

def get_collection(collection_name):
    """
    Returns a MongoDB collection instance.
    
    Args:
        collection_name (str): Name of the collection to access
        
    Returns:
        pymongo.collection.Collection: MongoDB collection instance
        
    Raises:
        ConnectionFailure: If connection to MongoDB fails
    """
    try:
        db = get_mongodb_connection()
        return db[collection_name]
    except Exception as e:
        raise ConnectionFailure(f"Failed to access collection {collection_name}: {e}")

def is_valid_objectid(value):
    """
    Check if a value is a valid MongoDB ObjectId.
    
    Args:
        value: Value to check
        
    Returns:
        bool: True if valid ObjectId, False otherwise
    """
    if not value:
        return False
    try:
        ObjectId(str(value))
        return True
    except (TypeError, ValueError):
        return False

def get_object_id(value):
    """
    Safely convert a value to ObjectId.
    
    Args:
        value: Value to convert to ObjectId
        
    Returns:
        bson.ObjectId: The ObjectId if conversion is successful, None otherwise
    """
    if not value:
        return None
    try:
        return ObjectId(str(value))
    except (TypeError, ValueError):
        return None

def object_id_to_str(obj):
    """
    Recursively convert ObjectId to string in a dictionary or list.
    
    Args:
        obj: Object containing ObjectIds to convert
        
    Returns:
        Object with ObjectIds converted to strings
    """
    if isinstance(obj, ObjectId):
        return str(obj)
    elif isinstance(obj, dict):
        return {k: object_id_to_str(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [object_id_to_str(x) for x in obj]
    return obj

def ensure_indexes():
    """
    Ensure that all required indexes are created in MongoDB.
    This should be called during application startup.
    """
    try:
        db = get_mongodb_connection()
        
        # Example indexes - customize based on your query patterns
        db.users.create_index('email', unique=True)
        db.users.create_index('username', unique=True)
        db.events.create_index('created_by')
        db.events.create_index('date_time')
        db.bookings.create_index('user')
        db.bookings.create_index('event')
        
    except Exception as e:
        # Log the error but don't crash the application
        print(f"Error creating indexes: {e}")

def check_connection():
    """
    Check if MongoDB is accessible.
    
    Returns:
        tuple: (bool, str) - (is_connected, message)
    """
    try:
        client = get_mongodb_connection().client
        client.server_info()
        return True, "Successfully connected to MongoDB"
    except Exception as e:
        return False, f"MongoDB connection failed: {str(e)}"
