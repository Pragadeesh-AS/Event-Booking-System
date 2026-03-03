import logging
from datetime import datetime, timedelta
from django.conf import settings
from django.utils import timezone
from .models import Booking, Event, UserProfile

logger = logging.getLogger(__name__)

def site_context(request):
    """
    Global context processor that adds common data to all templates.
    """
    return {
        'SITE_NAME': getattr(settings, 'SITE_NAME', 'Event Booking System'),
        'CURRENT_YEAR': datetime.now().year,
        'DEBUG': settings.DEBUG,
        'GOOGLE_ANALYTICS_ID': getattr(settings, 'GOOGLE_ANALYTICS_ID', None),
        'is_production': not settings.DEBUG,
        'current_path': request.path,
        'current_time': timezone.now(),
    }

def user_context(request):
    """
    Context processor that adds user-related data to all templates.
    """
    context = {}
    
    if request.user.is_authenticated:
        try:
            profile = UserProfile.objects.get(user=request.user)
            context['user_profile'] = profile
            context['user_avatar'] = profile.profile_picture.url if profile.profile_picture else None
            
            # Add user's full name if available
            context['user_full_name'] = f"{request.user.first_name} {request.user.last_name}".strip()
            if not context['user_full_name']:
                context['user_full_name'] = request.user.username
                
        except UserProfile.DoesNotExist:
            context['user_profile'] = None
            context['user_avatar'] = None
            context['user_full_name'] = request.user.username
    
    return context

def organizer_notifications(request):
    """
    Context processor to add notification counts to all templates.
    All authenticated users can be organizers and book tickets.
    """
    default_context = {
        'is_organizer': False,
        'pending_payments_count': 0,
        'has_created_events': False,
        'user_bookings_count': 0,
        'pending_bookings_count': 0,
        'upcoming_events_count': 0,
        'recent_notifications': [],
    }

    if not request.user.is_authenticated:
        return default_context

    try:
        # Start with default context
        context = default_context.copy()
        
        # All authenticated users are potential organizers
        context['is_organizer'] = True

        # Check if user has any events they created
        user_events = Event.objects.filter(created_by=request.user)
        context['has_created_events'] = user_events.exists()

        if context['has_created_events']:
            # Count pending payments for organizer's events
            pending_bookings = Booking.objects.filter(
                event__in=user_events,
                payment_status='pending_verification'
            )
            context['pending_payments_count'] = pending_bookings.count()

        # Add booking-related context for the current user
        user_bookings = Booking.objects.filter(user=request.user)
        context['user_bookings_count'] = user_bookings.count()
        
        # Count upcoming bookings (events in the future)
        upcoming_bookings = user_bookings.filter(
            event__date_time__gt=timezone.now()
        )
        context['upcoming_events_count'] = upcoming_bookings.count()
        
        # Count pending bookings
        context['pending_bookings_count'] = user_bookings.filter(
            payment_status='pending_verification'
        ).count()
        
        return context
        
    except Exception as e:
        logger.error(
            "Error in organizer_notifications context processor: %s",
            str(e),
            exc_info=True,
            extra={'user_id': request.user.id}
        )
        return default_context
    except Exception as e:
        # Handle ObjectId errors in session
        print(f"Session ObjectId error in context processor: {e}")
        # Clear the problematic session by returning safe defaults
        context['pending_payments_count'] = 0
        context['is_organizer'] = False
        context['has_created_events'] = False
        context['user_bookings_count'] = 0
        context['pending_bookings_count'] = 0

    return context
