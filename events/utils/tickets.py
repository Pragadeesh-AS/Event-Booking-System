import os
from io import BytesIO
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, KeepTogether
from reportlab.lib.units import inch, mm
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.graphics import renderPDF
from django.conf import settings
from django.utils import timezone
from django.core.files import File
from django.template.loader import render_to_string
from django.utils.translation import gettext_lazy as _
import qrcode
from PIL import Image as PILImage


def generate_qr_code_image(data, size=150):
    """Generate QR code image and return as ReportLab Image"""
    # Create QR code
    qr = qrcode.QRCode(
        version=1,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=10,
        border=4,
    )
    qr.add_data(data)
    qr.make(fit=True)

    # Create image
    qr_img = qr.make_image(fill_color="black", back_color="white")

    # Save to BytesIO
    img_buffer = BytesIO()
    qr_img.save(img_buffer, format='PNG')
    img_buffer.seek(0)

    # Create ReportLab Image
    return Image(img_buffer, width=size, height=size)


def generate_ticket_pdf(booking):
    """
    Generate a modern PDF ticket for a booking with QR code.

    Args:
        booking: The booking instance

    Returns:
        bytes: The generated PDF content
    """
    # Create a file-like buffer to receive PDF data
    buffer = BytesIO()

    # Create the PDF object with custom page size
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=40, leftMargin=40,
        topMargin=40, bottomMargin=40
    )

    # Container for the 'Flowable' objects
    elements = []

    # Get styles
    styles = getSampleStyleSheet()

    # Custom styles
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=28,
        spaceAfter=20,
        alignment=1,  # Center aligned
        textColor=colors.black,
        fontName='Helvetica-Bold'
    )

    header_style = ParagraphStyle(
        'CustomHeader',
        parent=styles['Heading2'],
        fontSize=16,
        spaceAfter=10,
        alignment=1,
        textColor=colors.black,
        fontName='Helvetica-Bold'
    )

    info_style = ParagraphStyle(
        'CustomInfo',
        parent=styles['Normal'],
        fontSize=12,
        spaceAfter=8,
        alignment=0,
        textColor=colors.black,
        fontName='Helvetica'
    )

    bold_info_style = ParagraphStyle(
        'CustomBoldInfo',
        parent=styles['Normal'],
        fontSize=12,
        spaceAfter=8,
        alignment=0,
        textColor=colors.black,
        fontName='Helvetica-Bold'
    )

    # Add decorative border pattern
    border_pattern = Table([
        ['* * * * * EVENT HORIZON BOOKING SYSTEM * * * * *']
    ], colWidths=[6*inch])
    border_pattern.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#9B59B6')),  # Purple
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 12),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(border_pattern)
    elements.append(Spacer(1, 10))

    # Title with colorful gradient-like design
    title_table = Table([
        ['EVENT HORIZON TICKET']
    ], colWidths=[6*inch])
    title_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#4A90E2')),  # Blue gradient
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 20),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 20),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 20),
        ('ROUNDEDCORNERS', (0, 0), (-1, -1), 10),
    ]))
    elements.append(title_table)
    elements.append(Spacer(1, 30))

    # Event title
    event = booking.event
    elements.append(Paragraph(f"<b>{event.title}</b>", header_style))
    elements.append(Spacer(1, 20))

    # Create event details section with colorful icons
    event_details_data = [
        ["Date & Time:", f"{event.date_time.strftime('%A, %B %d, %Y at %I:%M %p')}"],
        ["Location:", f"{event.location}"],
        ["Booking Reference:", f"{booking.booking_reference}"],
        ["Attendee:", f"{booking.user.get_full_name() or booking.user.username}"],
        ["Number of Tickets:", f"{booking.num_tickets}"],
        ["Total Amount:", f"₹{safe_decimal_to_float(booking.total_amount):,.0f}"],
    ]

    # Create event details table with colorful styling
    details_table = Table(event_details_data, colWidths=[2*inch, 3.5*inch])
    details_table.setStyle(TableStyle([
        # General styling
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica'),
        ('FONTSIZE', (0, 0), (-1, -1), 12),
        ('LEFTPADDING', (0, 0), (-1, -1), 15),
        ('RIGHTPADDING', (0, 0), (-1, -1), 15),
        ('TOPPADDING', (0, 0), (-1, -1), 12),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 12),

        # Alignment
        ('ALIGN', (0, 0), (0, -1), 'LEFT'),  # Labels left aligned
        ('ALIGN', (1, 0), (1, -1), 'LEFT'),  # Values left aligned
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),

        # Colorful row backgrounds
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#E8F4FD')),  # Light blue
        ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#FFF2E8')),  # Light orange
        ('BACKGROUND', (0, 2), (-1, 2), colors.HexColor('#E8F5E8')),  # Light green
        ('BACKGROUND', (0, 3), (-1, 3), colors.HexColor('#F5E8F5')),  # Light purple
        ('BACKGROUND', (0, 4), (-1, 4), colors.HexColor('#FFF8E8')),  # Light yellow
        ('BACKGROUND', (0, 5), (-1, 5), colors.HexColor('#E8F8F5')),  # Light mint

        # Border styling
        ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#4A90E2')),
        ('INNERGRID', (0, 0), (-1, -1), 1, colors.HexColor('#B0C4DE')),

        # Font weight for labels
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('TEXTCOLOR', (0, 0), (0, -1), colors.HexColor('#2C3E50')),  # Dark blue-gray for labels
    ]))

    elements.append(details_table)
    elements.append(Spacer(1, 25))

    # Generate QR code data
    qr_data = f"Event: {event.title}\nBooking: {booking.booking_reference}\nAttendee: {booking.user.get_full_name() or booking.user.username}\nTickets: {booking.num_tickets}"
    qr_image = generate_qr_code_image(qr_data, size=150)

    # Create colorful QR code section
    qr_table = Table([
        ["SCAN QR CODE FOR ENTRY", ""],
        [qr_image, "Quick Check-In Instructions:\n\n• Scan this QR code at the venue entrance\n• Show this ticket to event staff\n• Have your ID ready for verification\n• Enjoy the event!\n\nThis code contains all your booking\ninformation and ticket details."]
    ], colWidths=[2*inch, 3.5*inch])
    qr_table.setStyle(TableStyle([
        # Header row with gradient-like color
        ('SPAN', (0, 0), (1, 0)),  # Span header across both columns
        ('BACKGROUND', (0, 0), (1, 0), colors.HexColor('#FF6B6B')),  # Coral red
        ('TEXTCOLOR', (0, 0), (1, 0), colors.white),
        ('FONTNAME', (0, 0), (1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (1, 0), 14),
        ('ALIGN', (0, 0), (1, 0), 'CENTER'),
        ('TOPPADDING', (0, 0), (1, 0), 12),
        ('BOTTOMPADDING', (0, 0), (1, 0), 12),

        # QR code cell styling
        ('ALIGN', (0, 1), (0, 1), 'CENTER'),
        ('VALIGN', (0, 1), (0, 1), 'MIDDLE'),
        ('BACKGROUND', (0, 1), (0, 1), colors.HexColor('#F8F9FA')),  # Light gray background for QR

        # Instructions text styling
        ('ALIGN', (1, 1), (1, 1), 'LEFT'),
        ('VALIGN', (1, 1), (1, 1), 'MIDDLE'),
        ('FONTNAME', (1, 1), (1, 1), 'Helvetica'),
        ('FONTSIZE', (1, 1), (1, 1), 11),
        ('BACKGROUND', (1, 1), (1, 1), colors.HexColor('#E8F8F5')),  # Light mint background
        ('TEXTCOLOR', (1, 1), (1, 1), colors.HexColor('#2C3E50')),

        # Padding
        ('LEFTPADDING', (0, 1), (-1, 1), 15),
        ('RIGHTPADDING', (0, 1), (-1, 1), 15),
        ('TOPPADDING', (0, 1), (-1, 1), 20),
        ('BOTTOMPADDING', (0, 1), (-1, 1), 20),

        # Border styling
        ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#FF6B6B')),
        ('INNERGRID', (0, 1), (-1, 1), 1, colors.HexColor('#FFB6B6')),
    ]))

    elements.append(qr_table)
    elements.append(Spacer(1, 30))

    # Colorful instructions banner
    instructions_table = Table([
        ['IMPORTANT: PRESENT THIS TICKET AT ENTRANCE']
    ], colWidths=[6*inch])
    instructions_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#4ECDC4')),  # Turquoise
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 14),
        ('TOPPADDING', (0, 0), (-1, -1), 15),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 15),
        ('BOX', (0, 0), (-1, -1), 3, colors.HexColor('#45B7B8')),
    ]))
    elements.append(instructions_table)

    elements.append(Spacer(1, 20))

    # Colorful footer
    footer_table = Table([
        [f"Generated on {timezone.now().strftime('%B %d, %Y at %I:%M %p')} | Event Horizon Booking System"]
    ], colWidths=[6*inch])
    footer_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#F39C12')),  # Orange
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('BOX', (0, 0), (-1, -1), 2, colors.HexColor('#E67E22')),
    ]))
    elements.append(footer_table)

    elements.append(Spacer(1, 10))

    # Bottom decorative border
    bottom_border = Table([
        ['* * * * * THANK YOU FOR CHOOSING EVENT HORIZON * * * * *']
    ], colWidths=[6*inch])
    bottom_border.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor('#9B59B6')),  # Purple
        ('TEXTCOLOR', (0, 0), (-1, -1), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 12),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(bottom_border)

    # Build the PDF
    doc.build(elements)

    # File buffer is ready for reading
    buffer.seek(0)

    # Return the raw PDF content
    return buffer.getvalue()


def generate_ticket_filename(booking, filename='ticket.pdf'):
    """
    Generate a filename for the ticket PDF.

    Args:
        booking: The booking instance
        filename: The base filename

    Returns:
        str: The generated filename
    """
    _, ext = os.path.splitext(filename)
    return f'ticket_{booking.booking_reference}{ext}'


def validate_object_id(object_id, model):
    """
    Validate if an object ID exists in the database.
    
    Args:
        object_id: The ID to validate
        model: The model class to check against
        
    Returns:
        bool: True if valid, False otherwise
    """
    try:
        return model.objects.filter(pk=object_id).exists()
    except (ValueError, model.DoesNotExist):
        return False


def safe_object_id_lookup(model, object_id, **kwargs):
    """
    Safely get an object by ID with optional additional filters, returning None if not found.

    Args:
        model: The model class to query
        object_id: The ID to look up
        **kwargs: Additional filter criteria (e.g., user=request.user)

    Returns:
        The object or None if not found
    """
    try:
        filter_kwargs = {'pk': object_id}
        filter_kwargs.update(kwargs)
        return model.objects.get(**filter_kwargs)
    except (ValueError, model.DoesNotExist):
        return None


def safe_decimal_to_float(value):
    """
    Safely convert a value (including Decimal128) to float.
    Handles Decimal128, Decimal, and other numeric types.

    Args:
        value: The value to convert (can be Decimal128, Decimal, int, float, etc.)

    Returns:
        float: The converted float value, or 0.0 if conversion fails
    """
    if value is None:
        return 0.0

    # Check if it's a Decimal128 (MongoDB)
    if hasattr(value, 'to_decimal'):
        # Convert Decimal128 to decimal.Decimal first, then to float
        return float(value.to_decimal())

    # Handle regular decimal.Decimal and other types
    try:
        return float(value)
    except (ValueError, TypeError):
        return 0.0
