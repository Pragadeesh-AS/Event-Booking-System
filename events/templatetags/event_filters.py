from datetime import datetime, time
from django import template
from django.utils import timezone
from django.template.defaultfilters import date as date_filter
from django.utils.translation import gettext_lazy as _


register = template.Library()

@register.filter(expects_localtime=True)
def humanize_date(dt):
    """
    Format a date in a more human-readable way.
    Examples:
        - Today, 3:30 PM
        - Tomorrow, 10:00 AM
        - Monday, 2:00 PM
        - Jan 28, 2023, 2:00 PM
    """
    if not dt:
        return ""
        
    now = timezone.now()
    delta = dt.date() - now.date()
    
    if delta.days == 0:
        return _("Today, {time}").format(time=date_filter(dt, "P"))
    elif delta.days == 1:
        return _("Tomorrow, {time}").format(time=date_filter(dt, "P"))
    elif delta.days < 7:  # Within the next week
        return _("{weekday}, {time}").format(
            weekday=date_filter(dt, "l"),
            time=date_filter(dt, "P")
        )
    else:
        return date_filter(dt, "M j, Y, P")  # Jan 28, 2023, 2:00 PM

@register.filter
def duration(value):
    """
    Format a duration in minutes as hours and minutes.
    Example: 90 -> "1h 30m"
    """
    if not value:
        return ""
    hours = value // 60
    minutes = value % 60
    if hours > 0 and minutes > 0:
        return _("{}h {}m").format(hours, minutes)
    elif hours > 0:
        return _("{}h").format(hours)
    else:
        return _("{}m").format(minutes)

@register.filter
def is_future(dt):
    """Check if a datetime is in the future."""
    if not dt:
        return False
    return dt > timezone.now()

@register.filter
def is_past(dt):
    """Check if a datetime is in the past."""
    if not dt:
        return True
    return dt < timezone.now()

@register.filter
def days_until(dt):
    """Return the number of days until the given date."""
    if not dt:
        return ""
    delta = dt.date() - timezone.now().date()
    if delta.days == 0:
        return _("Today")
    elif delta.days == 1:
        return _("Tomorrow")
    elif delta.days > 1:
        return _("in {} days").format(delta.days)
    else:
        return _("{} days ago").format(abs(delta.days))

@register.filter
def format_currency(value, currency="USD"):
    """Format a number as currency."""
    if value is None:
        return ""

    # Simple currency formatting - you might want to use a more robust solution
    # like django.contrib.humanize or Babel in production
    if currency.upper() == "USD":
        return "${:,.2f}".format(float(value))
    elif currency.upper() == "EUR":
        return "€{:,.2f}".format(float(value))
    elif currency.upper() == "GBP":
        return "£{:,.2f}".format(float(value))
    else:
        return "{} {:,.2f}".format(currency.upper(), float(value))


@register.filter
def mul(value, arg):
    """Multiply the value by the argument."""
    try:
        # Handle Decimal128 and other types safely
        from ..utils import safe_decimal_to_float
        value_float = safe_decimal_to_float(value)
        arg_float = float(arg)
        return value_float * arg_float
    except (ValueError, TypeError):
        return 0


@register.filter
def safe_price(value):
    """Safely convert price to float for display."""
    try:
        from ..utils import safe_decimal_to_float
        return safe_decimal_to_float(value)
    except (ValueError, TypeError):
        return 0


@register.filter
def decimal128_to_float(value):
    """Convert Decimal128 to float for template display."""
    try:
        # Handle MongoDB Decimal128
        if hasattr(value, 'to_decimal'):
            from decimal import Decimal
            decimal_value = Decimal(str(value.to_decimal()))
            return float(decimal_value)
        # Handle regular Decimal
        elif hasattr(value, '__float__'):
            return float(value)
        else:
            return float(value)
    except (ValueError, TypeError, AttributeError):
        return 0.0


@register.filter
def payment_method_display(value):
    """Convert payment method code to display name."""
    payment_methods = {
        'upi_id': 'UPI ID',
        'scanner': 'QR Code Scanner',
        'card': 'Credit/Debit Card',
        'bank_transfer': 'Bank Transfer',
        'cash': 'Cash',
        'other': 'Other',
        'upi': 'UPI',
        'net_banking': 'Net Banking',
        'wallet': 'Digital Wallet'
    }
    return payment_methods.get(value, value.title() if value else 'Not specified')


@register.filter
def inr_currency(value):
    """Format value as Indian Rupee currency."""
    try:
        # Convert Decimal128 if needed
        if hasattr(value, 'to_decimal'):
            from decimal import Decimal
            decimal_value = Decimal(str(value.to_decimal()))
            float_value = float(decimal_value)
        else:
            float_value = float(value)

        # Format as Indian currency
        return "₹{:,.0f}".format(float_value)
    except (ValueError, TypeError, AttributeError):
        return "₹0"
