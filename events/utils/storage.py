import os
import hashlib
import uuid
from datetime import datetime, timedelta
from django.core.files.storage import FileSystemStorage
from django.conf import settings
from django.core.files import File
from PIL import Image
from io import BytesIO
import logging

logger = logging.getLogger(__name__)


def get_upload_path(instance, filename):
    """
    Generate a unique upload path for files.
    
    The path is structured as: <model_name>/<year>/<month>/<random_uuid>_<filename>
    """
    # Get the model name (lowercase)
    model_name = instance.__class__.__name__.lower()
    
    # Generate a unique filename
    ext = filename.split('.')[-1].lower()
    unique_id = uuid.uuid4().hex[:8]
    new_filename = f"{unique_id}_{filename}"
    
    # Create path with year and month for better organization
    now = datetime.now()
    path = os.path.join(
        model_name,
        str(now.year),
        f"{now.month:02d}",
        new_filename
    )
    
    return path


class OptimizedImageStorage(FileSystemStorage):
    """
    Custom storage that optimizes uploaded images.
    Reduces file size while maintaining quality.
    """
    def save(self, name, content, max_width=1920, max_height=1080, quality=85, **kwargs):
        """
        Save the uploaded image and optimize it.
        
        Args:
            name: The name of the file to save
            content: The file content
            max_width: Maximum width in pixels
            max_height: Maximum height in pixels
            quality: Image quality (1-100)
            
        Returns:
            The saved file name
        """
        # Only process image files
        if not content.content_type.startswith('image/'):
            return super().save(name, content, **kwargs)
            
        try:
            # Open the image
            img = Image.open(content)
            
            # Convert to RGB if necessary (for PNG with transparency)
            if img.mode in ('RGBA', 'P'):
                img = img.convert('RGB')
            
            # Calculate new dimensions while maintaining aspect ratio
            width, height = img.size
            if width > max_width or height > max_height:
                ratio = min(max_width/width, max_height/height)
                new_width = int(width * ratio)
                new_height = int(height * ratio)
                img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
            
            # Save the optimized image to a BytesIO object
            temp_file = BytesIO()
            img.save(temp_file, format='JPEG', quality=quality, optimize=True)
            temp_file.seek(0)
            
            # Create a new Django file-like object
            file = File(temp_file, name=name)
            
            # Save the file using the parent class
            return super().save(name, file, **kwargs)
            
        except Exception as e:
            logger.error(f"Error optimizing image {name}: {str(e)}")
            # If optimization fails, save the original file
            return super().save(name, content, **kwargs)
        finally:
            if 'temp_file' in locals():
                temp_file.close()


def delete_old_files(directory, days=30):
    """
    Delete files older than the specified number of days.
    
    Args:
        directory: The directory to clean up
        days: Delete files older than this many days
    """
    if not os.path.exists(directory):
        return
        
    now = datetime.now()
    cutoff = now - timedelta(days=days)
    
    for root, dirs, files in os.walk(directory, topdown=False):
        for name in files:
            file_path = os.path.join(root, name)
            try:
                mtime = datetime.fromtimestamp(os.path.getmtime(file_path))
                if mtime < cutoff:
                    try:
                        os.remove(file_path)
                        logger.info(f"Deleted old file: {file_path}")
                    except OSError as e:
                        logger.error(f"Error deleting file {file_path}: {str(e)}")
            except OSError as e:
                logger.error(f"Error getting file info for {file_path}: {str(e)}")
        
        # Remove empty directories
        for name in dirs:
            dir_path = os.path.join(root, name)
            try:
                if not os.listdir(dir_path):
                    os.rmdir(dir_path)
                    logger.info(f"Removed empty directory: {dir_path}")
            except OSError as e:
                logger.error(f"Error removing directory {dir_path}: {str(e)}")


def get_file_hash(file_path, algorithm='sha256', chunk_size=8192):
    """
    Calculate the hash of a file.
    
    Args:
        file_path: Path to the file
        algorithm: Hash algorithm to use (default: sha256)
        chunk_size: Size of chunks to read at a time
        
    Returns:
        The file's hash as a hexadecimal string
    """
    hash_func = hashlib.new(algorithm)
    
    try:
        with open(file_path, 'rb') as f:
            while chunk := f.read(chunk_size):
                hash_func.update(chunk)
        return hash_func.hexdigest()
    except IOError as e:
        logger.error(f"Error reading file {file_path}: {str(e)}")
        return None
