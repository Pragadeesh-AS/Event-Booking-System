from django.shortcuts import render
from django.views.decorators.csrf import requires_csrf_token
from django.template import RequestContext, loader
from django.http import JsonResponse

@requires_csrf_token
def page_not_found(request, exception, template_name='errors/404.html'):
    """Custom 404 error handler."""
    if request.path.startswith('/api/'):
        return JsonResponse({
            'error': 'Not Found',
            'status_code': 404,
            'message': 'The requested resource was not found on this server.'
        }, status=404)
    
    context = {
        'request_path': request.path,
        'exception': str(exception) if str(exception) else 'Page not found',
    }
    return render(request, template_name, context, status=404)

@requires_csrf_token
def server_error(request, template_name='errors/500.html'):
    """Custom 500 error handler."""
    if request.path.startswith('/api/'):
        return JsonResponse({
            'error': 'Internal Server Error',
            'status_code': 500,
            'message': 'An internal server error occurred.'
        }, status=500)
    
    return render(request, template_name, status=500)

@requires_csrf_token
def permission_denied(request, exception, template_name='errors/403.html'):
    """Custom 403 error handler."""
    if request.path.startswith('/api/'):
        return JsonResponse({
            'error': 'Permission Denied',
            'status_code': 403,
            'message': 'You do not have permission to access this resource.'
        }, status=403)
    
    context = {'exception': str(exception) if str(exception) else 'Permission denied'}
    return render(request, template_name, context, status=403)

@requires_csrf_token
def bad_request(request, exception, template_name='errors/400.html'):
    """Custom 400 error handler."""
    if request.path.startswith('/api/'):
        return JsonResponse({
            'error': 'Bad Request',
            'status_code': 400,
            'message': 'The request could not be understood by the server.'
        }, status=400)
    
    context = {'exception': str(exception) if str(exception) else 'Bad request'}
    return render(request, template_name, context, status=400)
