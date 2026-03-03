import pytz
from datetime import datetime
from django.conf import settings
from django.http import HttpResponsePermanentRedirect, HttpResponse
from django.utils import timezone
from django.utils.deprecation import MiddlewareMixin
from django.middleware.clickjacking import XFrameOptionsMiddleware

class TimezoneMiddleware(MiddlewareMixin):
    """
    Middleware to handle user timezone preferences.
    
    The timezone is determined in this order:
    1. User's timezone preference (if authenticated and set)
    2. Timezone from session
    3. Timezone from cookie
    4. Default timezone from settings
    """
    def process_request(self, request):
        tzname = None
        
        # Try to get timezone from user profile first
        if hasattr(request, 'user') and request.user.is_authenticated:
            try:
                profile = request.user.userprofile
                tzname = getattr(profile, 'timezone', None)
            except (AttributeError, Exception):
                # Handle any profile-related errors gracefully
                pass
        
        # If not set in profile, try to get from session
        if not tzname:
            tzname = request.session.get('django_timezone')
        
        # If not in session, try to get from cookie
        if not tzname:
            tzname = request.COOKIES.get('timezone')
            if tzname:
                request.session['django_timezone'] = tzname
        
        # If we have a timezone, activate it
        if tzname:
            try:
                timezone.activate(pytz.timezone(tzname))
            except (pytz.UnknownTimeZoneError, AttributeError):
                timezone.deactivate()
        else:
            # Use default timezone from settings
            timezone.deactivate()
        
        return None
    
    def process_response(self, request, response):
        # Set timezone in session if it's in the cookie but not in session
        if 'timezone' in request.COOKIES and 'django_timezone' not in request.session:
            request.session['django_timezone'] = request.COOKIES['timezone']
        return response

class SecurityHeadersMiddleware(MiddlewareMixin):
    """
    Add security headers to all responses.
    """
    def process_response(self, request, response):
        # Prevent clickjacking
        response['X-Frame-Options'] = 'SAMEORIGIN'
        
        # Enable XSS protection
        response['X-XSS-Protection'] = '1; mode=block'
        
        # Prevent MIME type sniffing
        response['X-Content-Type-Options'] = 'nosniff'
        
        # Referrer Policy
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'
        
        # Content Security Policy
        if settings.DEBUG:
            csp = "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval' https:; style-src 'self' 'unsafe-inline' https:; img-src 'self' data: https:;"
        else:
            csp = "default-src 'self'; script-src 'self' 'unsafe-inline' https:; style-src 'self' 'unsafe-inline'; img-src 'self' data:;"
        
        response['Content-Security-Policy'] = csp
        
        # Feature Policy
        response['Permissions-Policy'] = "geolocation=(), microphone=(), camera=()"
        
        return response

class WwwRedirectMiddleware:
    """
    Redirect www to non-www or vice versa.
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host()
        if host.startswith('www.'):
            # Redirect www to non-www
            return HttpResponsePermanentRedirect(
                'https://' + host[4:] + request.path
            )
        return self.get_response(request)
