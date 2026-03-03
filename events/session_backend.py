"""
Custom MongoDB session backend for handling ObjectId properly
"""

from django.contrib.sessions.backends.base import SessionBase
from django.utils import timezone
from bson import ObjectId
import pymongo
from django.conf import settings
import json


class SessionStore(SessionBase):
    """
    MongoDB session backend that properly handles ObjectId serialization
    """

    def __init__(self, session_key=None):
        super().__init__(session_key)
        self._client = None
        self._db = None
        self._collection = None
        self._session_cache = None

    @property
    def client(self):
        if self._client is None:
            self._client = pymongo.MongoClient(
                host=settings.DATABASES['default']['CLIENT']['host'],
                port=settings.DATABASES['default']['CLIENT']['port']
            )
        return self._client

    @property
    def db(self):
        if self._db is None:
            self._db = self.client[settings.DATABASES['default']['NAME']]
        return self._db

    @property
    def collection(self):
        if self._collection is None:
            self._collection = self.db['django_session']
        return self._collection

    def _serialize_data(self, data):
        """Serialize session data, handling ObjectId instances"""
        def objectid_serializer(obj):
            if isinstance(obj, ObjectId):
                return str(obj)
            raise TypeError(f"Object of type {type(obj)} is not JSON serializable")

        return json.dumps(data, default=objectid_serializer)

    def _deserialize_data(self, data):
        """Deserialize session data"""
        if data is None:
            return {}
        try:
            return json.loads(data)
        except (json.JSONDecodeError, TypeError):
            return {}

    def load(self):
        """Load session data from MongoDB"""
        try:
            session_doc = self.collection.find_one({
                'session_key': self.session_key,
                'expire_date': {'$gt': timezone.now()}
            })

            if session_doc:
                return self._deserialize_data(session_doc.get('session_data', '{}'))
            else:
                self._session_key = None
                return {}
        except Exception as e:
            print(f"Error loading session: {e}")
            self._session_key = None
            return {}

    def exists(self, session_key):
        """Check if session exists in MongoDB"""
        try:
            return self.collection.find_one({
                'session_key': session_key,
                'expire_date': {'$gt': timezone.now()}
            }) is not None
        except Exception:
            return False

    def create(self):
        """Create a new session with a new session key"""
        while True:
            self._session_key = self._get_new_session_key()
            try:
                self.save(must_create=True)
            except Exception:
                # If the session key already exists, try again
                continue
            self.modified = True
            return

    def save(self, must_create=False):
        """Save session data to MongoDB"""
        if self.session_key is None:
            self._session_key = self._get_new_session_key()

        try:
            session_data = self._serialize_data(self._get_session(no_load=must_create))
            expire_date = self.get_expiry_date()

            session_doc = {
                'session_key': self.session_key,
                'session_data': session_data,
                'expire_date': expire_date
            }

            if must_create:
                # Insert new session
                try:
                    self.collection.insert_one(session_doc)
                except Exception as e:
                    if "duplicate key" in str(e).lower():
                        # Session key already exists, raise exception to retry
                        raise
                    else:
                        print(f"Error creating session: {e}")
                        raise
            else:
                # Update or insert session
                self.collection.replace_one(
                    {'session_key': self.session_key},
                    session_doc,
                    upsert=True
                )
        except Exception as e:
            print(f"Error saving session: {e}")
            raise

    def delete(self, session_key=None):
        """Delete session from MongoDB"""
        if session_key is None:
            if self.session_key is None:
                return
            session_key = self.session_key

        try:
            self.collection.delete_one({'session_key': session_key})
        except Exception as e:
            print(f"Error deleting session: {e}")

    def cycle_key(self):
        """
        Create a new session key while retaining the current session data.
        """
        data = self._session
        key = self.session_key
        self.create()
        self._session_cache = data
        if key:
            self.delete(key)

    @classmethod
    def clear_expired(cls):
        """Clear expired sessions from MongoDB"""
        try:
            client = pymongo.MongoClient(
                host=settings.DATABASES['default']['CLIENT']['host'],
                port=settings.DATABASES['default']['CLIENT']['port']
            )
            db = client[settings.DATABASES['default']['NAME']]
            collection = db['django_session']

            result = collection.delete_many({
                'expire_date': {'$lt': timezone.now()}
            })
            print(f"Cleared {result.deleted_count} expired sessions")
        except Exception as e:
            print(f"Error clearing expired sessions: {e}")
