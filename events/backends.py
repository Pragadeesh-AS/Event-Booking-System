"""
Custom authentication backend for handling ObjectId with MongoDB
"""

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth import get_user_model
from bson import ObjectId
from bson.errors import InvalidId


class ObjectIdModelBackend(ModelBackend):
    """
    Custom authentication backend that properly handles ObjectId for MongoDB
    """

    def get_user(self, user_id):
        """
        Get user by ID, handling all possible ID formats
        """
        UserModel = get_user_model()
        
        if user_id is None:
            return None
            
        try:
            # If user_id is already an ObjectId or can be converted to one
            if isinstance(user_id, ObjectId):
                return UserModel.objects.get(pk=user_id)
                
            # If it's a string, try to convert to ObjectId if it's a valid format
            if isinstance(user_id, str):
                try:
                    # First try to convert to ObjectId if it's a 24-char hex string
                    if len(user_id) == 24:
                        return UserModel.objects.get(pk=ObjectId(user_id))
                    # Otherwise try to find by string ID
                    return UserModel.objects.get(pk=user_id)
                except (InvalidId, ValueError):
                    # If conversion to ObjectId fails, try to find by string ID
                    try:
                        return UserModel.objects.get(pk=user_id)
                    except UserModel.DoesNotExist:
                        return None
                        
            # If it's an integer, convert to string and try to find
            if isinstance(user_id, int):
                return UserModel.objects.get(pk=str(user_id))
                
        except UserModel.DoesNotExist:
            return None
        except Exception as e:
            print(f"Error in get_user: {e}")
            return None
            
        return None

    def authenticate(self, request, username=None, password=None, **kwargs):
        """
        Authenticate a user with the given username and password.
        """
        if not username or not password:
            return None

        UserModel = get_user_model()

        try:
            # Try to get user by username first
            user = None
            try:
                user = UserModel.objects.filter(username=username).first()
            except Exception as e:
                print(f"Username lookup error: {e}")

            # If not found by username, try email
            if not user:
                try:
                    user = UserModel.objects.filter(email=username).first()
                except Exception as e:
                    print(f"Email lookup error: {e}")

            # Check password if user found
            if user:
                try:
                    if user.check_password(password):
                        return user
                except Exception as e:
                    print(f"Password check error: {e}")

        except Exception as e:
            print(f"General authentication error: {e}")
            import traceback
            traceback.print_exc()

        return None
