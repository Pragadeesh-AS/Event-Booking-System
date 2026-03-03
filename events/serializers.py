"""
Custom session serializers for handling ObjectId with MongoDB
"""

import json
from bson import ObjectId
from django.contrib.sessions.serializers import JSONSerializer

def convert_object_ids(obj):
    """Recursively convert ObjectId to string in a dictionary"""
    if isinstance(obj, ObjectId):
        return str(obj)
    elif isinstance(obj, dict):
        return {k: convert_object_ids(v) for k, v in obj.items()}
    elif isinstance(obj, (list, tuple)):
        return [convert_object_ids(x) for x in obj]
    return obj

class ObjectIdJSONEncoder(json.JSONEncoder):
    """
    Custom JSON encoder that can handle ObjectId instances
    """
    def default(self, obj):
        if isinstance(obj, ObjectId):
            return str(obj)
        return super().default(obj)

class ObjectIdJSONSerializer(JSONSerializer):
    """
    Custom session serializer that handles ObjectId instances and user IDs
    """
    def dumps(self, obj):
        # Convert ObjectId to string before serialization
        obj = convert_object_ids(obj)
        return json.dumps(obj, cls=ObjectIdJSONEncoder, separators=(',', ':')).encode('latin-1')
    
    def loads(self, data):
        try:
            return json.loads(data.decode('latin-1'))
        except (UnicodeDecodeError, json.JSONDecodeError):
            # Fallback for corrupted session data
            return {}

# Make this the default session serializer
SESSION_SERIALIZER = 'events.serializers.ObjectIdJSONSerializer'
