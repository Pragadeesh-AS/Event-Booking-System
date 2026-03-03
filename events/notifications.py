from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from django.conf import settings
from django.template import RequestContext
from django.urls import reverse
from django.contrib.sites.shortcuts import get_current_site

def get_absolute_url(path):
    """Helper function to generate absolute URLs"""
    from django.conf import settings
    site_url = getattr(settings, 'SITE_URL', '').rstrip('/')
    path = str(path).lstrip('/')
    return f"{site_url}/{path}" if site_url else f"http://{get_current_site(None).domain}/{path}"

def send_payment_notification(booking, request=None):
    """
    Send a notification to the event organizer when a payment is made
    
    Args:
        booking: The Booking instance
        request: Optional HttpRequest object for building absolute URLs
    """
    if not booking.event.created_by.email:
        return False
        
    subject = f"New Payment Received for {booking.event.title}"
    
    # Generate the booking detail URL
    booking_path = reverse('booking_detail', args=[booking.id])
    booking_url = get_absolute_url(booking_path)
    
    # Prepare the context for the email template
    context = {
        'event': booking.event,
        'booking': booking,
        'user': booking.user,
        'organizer': booking.event.created_by,
        'booking_url': booking_url,
        'site_name': getattr(settings, 'SITE_NAME', 'Event Booking System'),
    }
    
    # If request is provided, add it to the context for absolute URLs
    if request is not None:
        context['request'] = request
    
    # Render the email content from template
    html_message = render_to_string('emails/payment_notification.html', context)
    plain_message = strip_tags(html_message)
    
    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=getattr(settings, 'DEFAULT_FROM_EMAIL', 'noreply@example.com'),
            recipient_list=[booking.event.created_by.email],
            html_message=html_message,
            fail_silently=False,
        )
        return True
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error(f"Error sending payment notification: {str(e)}")
        raise  # Re-raise the exception to be handled by the caller
