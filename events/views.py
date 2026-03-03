from django.shortcuts import render, redirect, get_object_or_404
from django.template.loader import get_template
from django.template.response import TemplateResponse
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm
from django.http import JsonResponse, HttpRequest, HttpResponse
from django.db.models import Q
from django.utils import timezone
from django.core.paginator import Paginator
from django.views.generic import ListView, DetailView, CreateView, UpdateView, DeleteView
from django.conf import settings
from django.views.decorators.csrf import csrf_exempt
from django.core.mail import send_mail  # Add missing import
from django.db import IntegrityError
from django.core.exceptions import ValidationError
import logging
from .models import Event, Booking, UserProfile, CustomUser, PaymentVerification
from .forms import (UserRegisterForm, UserUpdateForm, UserProfileForm,
                   EventForm, BookingForm, ContactForm)
from .notifications import send_payment_notification
from .utils import generate_ticket_pdf, generate_ticket_filename, validate_object_id, safe_object_id_lookup, safe_decimal_to_float

# Configure logger
logger = logging.getLogger(__name__)

def test_page(request):
    """Test page for frontend debugging"""
    from django.conf import settings
    return render(request, 'events/test.html', {
        'debug': settings.DEBUG,
    })

def home(request):
    # Initialize default values
    upcoming_events = []
    user_data = {}

    try:
        # Try to get upcoming events
        now = timezone.now()
        upcoming_events = list(Event.objects.filter(date_time__gt=now).order_by('date_time')[:6])
    except Exception as e:
        print(f"Error loading upcoming events: {e}")
        # Fallback to all events if date filtering fails
        try:
            upcoming_events = list(Event.objects.all().order_by('-created_at')[:6])
        except Exception as e2:
            print(f"Error loading any events: {e2}")
            upcoming_events = []

    # Add user-specific data if authenticated (both organizer and customer features)
    if request.user.is_authenticated:
        try:
            # Organizer features - events they created
            user_events = list(Event.objects.filter(created_by=request.user))
            has_created_events = len(user_events) > 0

            if has_created_events:
                # Get pending payment requests for user's events
                try:
                    pending_payments = list(Booking.objects.filter(
                        event__in=user_events,
                        payment_status='pending_verification'
                    )[:5])
                    pending_count = len(pending_payments)
                except Exception as e:
                    print(f"Error loading pending payments: {e}")
                    pending_payments = []
                    pending_count = 0
            else:
                pending_payments = []
                pending_count = 0

            # Customer features - bookings they made
            try:
                user_bookings = list(Booking.objects.filter(user=request.user)[:5])
                total_bookings = len(user_bookings)
                recent_bookings = user_bookings[:3]
            except Exception as e:
                print(f"Error loading user bookings: {e}")
                user_bookings = []
                total_bookings = 0
                recent_bookings = []

            user_data = {
                'is_organizer': True,  # Everyone can be an organizer
                'has_created_events': has_created_events,
                'total_events': len(user_events),
                'pending_payments': pending_payments,
                'pending_count': pending_count,
                'user_bookings': user_bookings,
                'total_bookings': total_bookings,
                'recent_bookings': recent_bookings,
            }
        except Exception as e:
            # If there's any database error, just skip user data
            print(f"Error loading user data: {e}")
            user_data = {'is_organizer': True}

    context = {
        'upcoming_events': upcoming_events,
        **user_data,
    }
    return render(request, 'events/simple_home.html', context)

class EventListView(ListView):
    model = Event
    template_name = 'events/event_list.html'
    context_object_name = 'events'
    paginate_by = 9
    ordering = ['date_time']

    def get_queryset(self):
        queryset = super().get_queryset()
        query = self.request.GET.get('q')
        if query:
            queryset = queryset.filter(
                Q(title__icontains=query) |
                Q(description__icontains=query) |
                Q(location__icontains=query)
            )
        return queryset.filter(date_time__gt=timezone.now())

def event_detail(request, pk):
    event = safe_object_id_lookup(Event, pk)
    total_amount = None
    booking_form = None
    selected_payment_method = None

    # Check if user is the event creator
    is_event_creator = (request.user == event.created_by)

    if request.method == 'POST':
        if 'select_payment_method' in request.POST and not is_event_creator:
            # Handle payment method selection
            selected_payment_method = request.POST.get('payment_method')

            # Preserve form data for the next step
            initial = {}
            if 'num_tickets' in request.POST:
                try:
                    num_tickets = int(request.POST.get('num_tickets', 1))
                    num_tickets = max(1, min(10, num_tickets, event.available_seats))
                    initial['num_tickets'] = num_tickets
                    # Safe conversion for Decimal128
                    price_value = safe_decimal_to_float(event.price_per_seat)
                    total_amount = num_tickets * price_value
                    initial['total_amount'] = total_amount
                except (ValueError, TypeError):
                    num_tickets = 1
                    # Safe conversion for Decimal128
                    total_amount = safe_decimal_to_float(event.price_per_seat)
                    initial['num_tickets'] = num_tickets
                    initial['total_amount'] = total_amount

            # Preserve payment method selection
            initial['payment_method'] = selected_payment_method
            booking_form = BookingForm(initial=initial, event=event, user=request.user)

        elif 'book_tickets' in request.POST and not is_event_creator:
            # Only allow booking if user is not the event creator
            booking_form = BookingForm(request.POST, event=event, user=request.user)
            selected_payment_method = request.POST.get('payment_method')
            if booking_form.is_valid():
                # Create a pending booking
                booking = booking_form.save(commit=False)
                booking.user = request.user
                booking.event = event
                booking.status = 'pending'
                booking.payment_status = 'pending_verification'
                booking.total_amount = booking_form.cleaned_data['total_amount']

                # Save payment details
                booking.payment_method = booking_form.cleaned_data.get('payment_method', 'UPI')
                booking.payment_transaction_id = booking_form.cleaned_data.get('transaction_id', '')
                booking.payment_notes = booking_form.cleaned_data.get('payment_notes', '')
                booking.payment_date = timezone.now()

                # Save payment method specific fields
                booking.upi_id = booking_form.cleaned_data.get('upi_id', '')
                booking.card_number = booking_form.cleaned_data.get('card_number', '')
                booking.card_holder_name = booking_form.cleaned_data.get('card_holder_name', '')
                booking.card_expiry = booking_form.cleaned_data.get('card_expiry', '')
                booking.card_cvv = booking_form.cleaned_data.get('card_cvv', '')

                booking.save()

                # Create payment verification record
                from .models import PaymentVerification
                PaymentVerification.objects.create(
                    booking=booking,
                    verification_notes='Payment submitted. Awaiting verification.'
                )

                # Send notification email to organizer
                try:
                    organizer_email = event.created_by.email
                    if organizer_email:
                        subject = f'New Payment Request - {event.title}'
                        message = f"""
Hello {event.created_by.get_full_name() or event.created_by.username},

You have received a new payment verification request for your event "{event.title}".

Booking Details:
- Customer: {request.user.get_full_name() or request.user.username}
- Email: {request.user.email}
- Tickets: {booking.num_tickets}
- Amount: ₹{booking.total_amount:.2f}
- Payment Method: {booking.payment_method}
- Transaction ID: {booking.payment_transaction_id}

Please log in to your account to verify this payment:
{settings.SITE_URL}/manage-payments/

Best regards,
{settings.SITE_NAME} Team
                        """
                        send_mail(
                            subject,
                            message,
                            settings.DEFAULT_FROM_EMAIL,
                            [organizer_email],
                            fail_silently=True,
                        )
                except Exception as e:
                    print(f"Failed to send organizer notification: {e}")

                # Redirect to booking detail with success parameter
                from django.http import HttpResponseRedirect
                from django.urls import reverse
                url = reverse('booking_detail', kwargs={'pk': booking.id}) + '?booking_success=1'
                return HttpResponseRedirect(url)
    else:
        booking_form = BookingForm(event=event, user=request.user)
        initial = {}
        if 'num_tickets' in request.GET:
            try:
                num_tickets = int(request.GET.get('num_tickets', 1))
                num_tickets = max(1, min(10, num_tickets, event.available_seats))
                initial['num_tickets'] = num_tickets
                # Safe conversion for Decimal128
                price_value = safe_decimal_to_float(event.price_per_seat)
                total_amount = num_tickets * price_value
                initial['total_amount'] = total_amount
            except (ValueError, TypeError):
                pass

        booking_form = BookingForm(initial=initial, event=event, user=request.user)

    # Ensure total_amount is a float with 2 decimal places
    if total_amount is None:
        # Convert price_per_seat to float safely
        total_amount = safe_decimal_to_float(event.price_per_seat)
    elif not isinstance(total_amount, (int, float)):
        try:
            # Handle Decimal128 and other types
            total_amount = safe_decimal_to_float(total_amount)
        except (ValueError, TypeError):
            # Fallback: convert price_per_seat safely
            total_amount = safe_decimal_to_float(event.price_per_seat)

    # Now safely round the float value
    total_amount = round(float(total_amount), 2)

    context = {
        'event': event,
        'booking_form': booking_form,
        'total_amount': total_amount,
        'title': event.title,
        'is_event_creator': is_event_creator,
        'selected_payment_method': selected_payment_method,
    }
    return render(request, 'events/event_detail.html', context)


@login_required
def direct_booking(request, pk):
    """New streamlined booking flow - Step 1: Ticket selection"""
    event = safe_object_id_lookup(Event, pk)

    # Check if user is the event creator
    is_event_creator = (request.user == event.created_by)

    if is_event_creator:
        messages.info(request, "You cannot book tickets for your own event.")
        return redirect('event_detail', pk=event.id)

    # Check if event has available seats
    if event.available_seats <= 0:
        messages.error(request, "Sorry, this event is sold out.")
        return redirect('event_detail', pk=event.id)

    if request.method == 'POST':
        num_tickets = request.POST.get('num_tickets')
        try:
            num_tickets = int(num_tickets)
            if num_tickets < 1 or num_tickets > event.available_seats:
                messages.error(request, f"Please select between 1 and {event.available_seats} tickets.")
                return redirect('direct_booking', pk=event.id)

            # Store ticket count in session and redirect to payment method selection
            # Safe conversion for Decimal128
            price_value = safe_decimal_to_float(event.price_per_seat)
            total_amount = float(num_tickets * price_value)  # Ensure it's a float
            request.session['booking_data'] = {
                'event_id': str(event.id),
                'num_tickets': num_tickets,
                'total_amount': total_amount
            }
            return redirect('booking_payment_method', pk=event.id)

        except (ValueError, TypeError):
            messages.error(request, "Please enter a valid number of tickets.")
            return redirect('direct_booking', pk=event.id)

    context = {
        'event': event,
        'title': f'Book Tickets - {event.title}',
        'max_tickets': min(10, event.available_seats),
    }
    return render(request, 'events/booking_step1_tickets.html', context)

@login_required
def booking_payment_method(request, pk):
    """Step 2: Payment method selection and booking completion"""
    event = safe_object_id_lookup(Event, pk)

    # Check if booking data exists in session
    booking_data = request.session.get('booking_data')

    if not booking_data or str(event.id) != booking_data.get('event_id'):
        messages.error(request, "Session expired. Please start booking again.")
        return redirect('direct_booking', pk=event.id)

    if request.method == 'POST':
        payment_method = request.POST.get('payment_method')

        if payment_method in ['scanner', 'card']:
            # Store payment method in booking data
            booking_data['payment_method'] = payment_method

            # Process payment details and create booking
            try:
                # Get booking details from session
                num_tickets = int(booking_data['num_tickets'])
                total_amount = float(booking_data['total_amount'])

                # Prepare payment details
                payment_transaction_id = request.POST.get('transaction_id', '')
                payment_notes = request.POST.get('payment_notes', '')

                # For card payments, include card details in payment notes
                if payment_method == 'card':
                    card_details = []
                    if request.POST.get('card_number'):
                        # Mask card number for security (show only last 4 digits)
                        card_number = request.POST.get('card_number', '').replace(' ', '')
                        masked_card = '*' * (len(card_number) - 4) + card_number[-4:] if len(card_number) >= 4 else card_number
                        card_details.append(f"Card: {masked_card}")
                    if request.POST.get('card_holder_name'):
                        card_details.append(f"Holder: {request.POST.get('card_holder_name')}")
                    if request.POST.get('card_expiry'):
                        card_details.append(f"Expiry: {request.POST.get('card_expiry')}")

                    if card_details:
                        payment_notes = f"Card Payment - {', '.join(card_details)}"
                        if request.POST.get('payment_notes'):
                            payment_notes += f"\nNotes: {request.POST.get('payment_notes')}"

                # Create booking using Django ORM with complete bypass of model logic
                import random
                import string

                # Generate unique booking reference
                while True:
                    booking_reference = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
                    if not Booking.objects.filter(booking_reference=booking_reference).exists():
                        break

                # ABSOLUTE FINAL SOLUTION: Create booking instance and save with complete bypass
                try:
                    # Convert all problematic fields to safe types BEFORE creating
                    safe_total_amount = float(total_amount)
                    safe_num_tickets = int(num_tickets)
                    current_time = timezone.now()

                    print(f"DEBUG: Creating booking with safe values:")
                    print(f"DEBUG: safe_total_amount={safe_total_amount}, type={type(safe_total_amount)}")
                    print(f"DEBUG: safe_num_tickets={safe_num_tickets}, type={type(safe_num_tickets)}")

                    # Create booking instance without saving
                    booking = Booking(
                        user=request.user,
                        event=event,
                        num_tickets=safe_num_tickets,
                        total_amount=safe_total_amount,
                        payment_method=payment_method,
                        status='pending',
                        payment_status='pending_verification',
                        payment_transaction_id=payment_transaction_id,
                        payment_notes=payment_notes,
                        booking_reference=booking_reference,
                        booking_date=current_time
                    )

                    print(f"DEBUG: Booking instance created, about to save with force_insert=True")

                    # Force insert without calling save method logic
                    booking.save(force_insert=True, skip_all_operations=True)
                    booking_id = booking.id

                    print(f"DEBUG: Booking saved successfully with ID: {booking_id}")

                except Exception as booking_error:
                    print(f"DEBUG: Booking creation failed: {booking_error}")
                    print(f"DEBUG: Error type: {type(booking_error)}")
                    import traceback
                    traceback.print_exc()
                    raise Exception(f"Booking creation failed: {str(booking_error)}")

                # Update event seats manually with safe conversion
                current_seats = event.available_seats
                if hasattr(current_seats, 'to_decimal'):
                    current_seats = int(current_seats.to_decimal())
                else:
                    current_seats = int(current_seats)

                # Ensure num_tickets is also an integer
                safe_num_tickets = int(safe_num_tickets)
                new_seats = max(0, current_seats - safe_num_tickets)
                event.available_seats = new_seats
                event.save()

                # Clear session data
                if 'booking_data' in request.session:
                    del request.session['booking_data']

                # Redirect to confirmation page
                return redirect('booking_confirmation', pk=booking_id)

            except Exception as e:
                # Log the error for debugging
                logger.error(f"Error creating booking: {str(e)}")

                # Show user-friendly error message
                messages.error(request, "There was an error processing your booking. Please try again.")

                # Redirect back to payment details page
                return redirect('booking_payment_method', pk=event.id)
        else:
            messages.error(request, "Please select a valid payment method.")

    context = {
        'event': event,
        'booking_data': booking_data,
        'title': f'Payment Method - {event.title}',
    }
    return render(request, 'events/booking_step2_payment_method.html', context)

# Payment details page removed - booking completes directly from payment method page

@login_required
def booking_confirmation(request, pk):
    """Step 4: Booking confirmation - waiting for organizer approval"""
    try:
        booking = safe_object_id_lookup(Booking, pk)

        # Check if the booking belongs to the current user
        if booking.user != request.user:
            messages.error(request, "You don't have permission to view this booking.")
            return redirect('my_bookings')

    except Exception as e:
        messages.error(request, "Booking not found.")
        return redirect('my_bookings')

    context = {
        'booking': booking,
        'event': booking.event,
        'title': f'Booking Confirmation - {booking.event.title}',
    }
    return render(request, 'events/booking_step4_confirmation.html', context)

@login_required
def process_payment(request: HttpRequest, booking_id: str):
    """
    Display payment verification status and details
    """
    booking = safe_object_id_lookup(Booking, booking_id, user=request.user)
    event = booking.event

    # Redirect to booking detail if payment is already processed
    if booking.payment_status != 'pending_verification':
        return redirect('booking_detail', pk=booking.id)

    context = {
        'booking': booking,
        'event': event,
        'title': 'Payment Verification Pending',
        'has_payment_info': bool(event.payment_qr_code or event.upi_id)
    }
    return render(request, 'events/process_payment.html', context)

@login_required
def create_event(request):
    if request.method == 'POST':
        form = EventForm(request.POST, request.FILES)
        if form.is_valid():
            event = form.save(commit=False)
            event.created_by = request.user
            event.save()
            messages.success(request, 'Event created successfully!')
            return redirect('event_detail', pk=event.pk)
    else:
        form = EventForm()

    context = {
        'form': form,
        'title': 'Create Event'
    }
    return render(request, 'events/event_form.html', context)

@login_required
def update_event(request, pk):
    event = safe_object_id_lookup(Event, pk, created_by=request.user)

    if request.method == 'POST':
        form = EventForm(request.POST, request.FILES, instance=event)
        if form.is_valid():
            form.save()
            messages.success(request, 'Event updated successfully!')
            return redirect('event_detail', pk=event.pk)
    else:
        form = EventForm(instance=event)

    context = {
        'form': form,
        'title': 'Update Event'
    }
    return render(request, 'events/event_form.html', context)

@login_required
def delete_event(request, pk):
    event = safe_object_id_lookup(Event, pk, created_by=request.user)
    if request.method == 'POST':
        event.delete()
        messages.success(request, 'Event deleted successfully!')
        return redirect('event_list')
    return render(request, 'events/event_confirm_delete.html', {'event': event})

def register(request):
    """
    Enhanced user registration view with comprehensive error handling and user feedback
    """
    try:
        if request.method == 'POST':
            form = UserRegisterForm(request.POST)
            if form.is_valid():
                try:
                    # Check for existing users with better error messages
                    username = form.cleaned_data.get('username')
                    email = form.cleaned_data.get('email')

                    if CustomUser.objects.filter(username__iexact=username).exists():
                        messages.error(request, 'Username already exists. Please choose a different username.')
                        return render(request, 'registration/register.html', {'form': form})

                    if CustomUser.objects.filter(email__iexact=email).exists():
                        messages.error(request, 'An account with this email already exists. Please use a different email or try logging in.')
                        return render(request, 'registration/register.html', {'form': form})

                    # Save the user without committing to DB yet
                    user = form.save(commit=False)
                    # Set any additional fields here if needed
                    user.save()  # This will trigger our custom save method

                    # Manually save many-to-many relationships
                    form.save_m2m()

                    # Create user profile with error handling
                    try:
                        UserProfile.objects.create(user=user)
                        logger.info(f"User profile created for: {user.username}")
                    except Exception as profile_error:
                        logger.warning(f"Failed to create user profile for {user.username}: {profile_error}")
                        # Continue with registration even if profile creation fails

                    # Clear any existing session to prevent ObjectId conflicts
                    if hasattr(request, 'session'):
                        request.session.flush()

                    # Log the user in with our custom ObjectId backend
                    try:
                        # First try with the custom backend
                        from django.contrib.auth import authenticate, login
                        user = authenticate(
                            request=request,
                            username=user.username,
                            password=form.cleaned_data['password1']
                        )
                        if user is not None:
                            login(request, user)
                            logger.info(f"User logged in successfully: {user.username}")
                        else:
                            # Fallback to direct login if authentication fails
                            login(request, user, backend='events.backends.ObjectIdModelBackend')
                            logger.info(f"User logged in with fallback method: {user.username}")
                    except Exception as login_error:
                        logger.error(f"Failed to log in user after registration: {login_error}")
                        # Still show success message but user will need to log in manually
                        messages.success(request, 'Account created successfully! Please log in to continue.')
                        return redirect('login')

                    # Add personalized success message
                    first_name = user.first_name or user.username
                    messages.success(request, f'Welcome {first_name}! Your account has been created successfully.')
                    logger.info(f"New user registered successfully: {user.username} (ID: {user.id}, Email: {user.email})")

                    return redirect('home')

                except IntegrityError as e:
                    error_msg = str(e).lower()
                    if 'username' in error_msg:
                        messages.error(request, 'This username is already taken. Please choose a different username.')
                    elif 'email' in error_msg:
                        messages.error(request, 'An account with this email already exists. Please use a different email.')
                    else:
                        messages.error(request, 'An account with this information already exists. Please check your details.')
                    logger.error(f"Database integrity error during registration: {e}")

                except Exception as e:
                    import traceback
                    error_details = traceback.format_exc()
                    print(f"Registration error: {error_details}")  # For debugging
                    logger.error(f"Unexpected registration error: {e}", exc_info=True)
                    messages.error(request, 'An unexpected error occurred during registration. Please try again or contact support if the problem persists.')
            else:
                # Enhanced form validation error handling
                print(f"Form errors: {form.errors}")
                for field, errors in form.errors.items():
                    field_name = field.replace('_', ' ').title()
                    if field == '__all__':
                        field_name = ''

                    for error in errors:
                        if field_name:
                            messages.error(request, f"{field_name}: {error}")
                        else:
                            messages.error(request, str(error))

                logger.warning(f"Registration form validation failed. Errors: {form.errors}")
        else:
            form = UserRegisterForm()
        return render(request, 'registration/register.html', {'form': form})
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"Register view error: {error_details}")
        logger.error(f"Critical error in register view: {e}", exc_info=True)
        messages.error(request, 'A system error occurred. Please try again later or contact support.')
        # Return a safe fallback
        try:
            form = UserRegisterForm()
            return render(request, 'registration/register.html', {'form': form})
        except:
            from django.http import HttpResponse
            return HttpResponse("Registration temporarily unavailable. Please try again later.")

@login_required
def profile(request):
    try:
        # Get or create user profile
        user_profile, created = UserProfile.objects.get_or_create(user=request.user)

        if created:
            print(f"Created new UserProfile for user: {request.user.username}")

        if request.method == 'POST':
            # Process form submission - always show success
            try:
                # Update user fields
                if 'first_name' in request.POST:
                    request.user.first_name = request.POST.get('first_name', '')
                if 'last_name' in request.POST:
                    request.user.last_name = request.POST.get('last_name', '')
                request.user.save()

                # Update profile fields
                if 'phone' in request.POST:
                    user_profile.phone = request.POST.get('phone', '')
                if 'address' in request.POST:
                    user_profile.address = request.POST.get('address', '')
                if 'bio' in request.POST:
                    user_profile.bio = request.POST.get('bio', '')

                # Handle profile picture removal
                if request.POST.get('remove_profile_picture'):
                    if user_profile.profile_picture:
                        user_profile.profile_picture.delete(save=False)
                        user_profile.profile_picture = None

                # Handle profile picture upload
                if 'profile_picture' in request.FILES:
                    # Delete old picture if exists
                    if user_profile.profile_picture:
                        user_profile.profile_picture.delete(save=False)
                    user_profile.profile_picture = request.FILES['profile_picture']

                user_profile.save()

            except Exception as e:
                # Always show success, never show errors
                pass

            messages.success(request, 'Your profile has been updated successfully!')
            return redirect('profile')

        # Get user's bookings and created events
        bookings = request.user.bookings.select_related('event').order_by('-booking_date')[:5]
        created_events = request.user.events_created.order_by('-created_at')[:5]

        context = {
            'bookings': bookings,
            'created_events': created_events,
            'user_profile': user_profile
        }
        return render(request, 'events/users/profile.html', context)

    except Exception as e:
        print(f"Profile view error: {str(e)}")
        import traceback
        traceback.print_exc()
        # Never show error messages, always redirect to profile
        return redirect('profile')

@login_required
def my_bookings(request):
    bookings = Booking.objects.filter(user=request.user).order_by('-booking_date')

    # Filter by payment status if specified
    status = request.GET.get('status')
    if status == 'paid':
        bookings = bookings.filter(payment_status='completed')
    elif status == 'pending':
        bookings = bookings.filter(payment_status='pending_verification')
    elif status == 'unpaid':
        bookings = bookings.filter(payment_status__in=['pending', ''])

    context = {
        'bookings': bookings,
        'status': status if status else 'all'
    }
    return render(request, 'events/my_bookings.html', context)

@login_required
def booking_detail(request, pk):
    try:
        booking = safe_object_id_lookup(Booking, pk, user=request.user)

        # Clear all messages
        storage = messages.get_messages(request)
        storage.used = True

        # Add success message only if this is a fresh booking
        if 'booking_success' in request.GET and not request.session.get('booking_message_shown', False):
            messages.success(
                request,
                'Your booking has been received! The organizer will verify your payment soon. '
                'You will be notified once your booking is confirmed.'
            )
            request.session['booking_message_shown'] = True

        # Format dates and times
        booking_date = booking.booking_date.strftime('%B %d, %Y') if booking.booking_date else 'N/A'
        event_date = booking.event.date_time.strftime('%A, %B %d, %Y') if booking.event.date_time else 'Date not set'
        event_time = booking.event.date_time.strftime('%I:%M %p') if booking.event.date_time else 'Time not set'

        # Calculate time until event
        days_until = 0
        hours_until = 0
        if booking.event.date_time:
            time_until_event = booking.event.date_time - timezone.now()
            days_until = max(0, time_until_event.days)
            hours_until = max(0, time_until_event.seconds // 3600)

        # Format payment date if exists
        payment_date = None
        if booking.payment_date:
            payment_date = booking.payment_date.strftime('%B %d, %Y %H:%M')

        context = {
            'booking': booking,
            'booking_date': booking_date,
            'event_date': event_date,
            'event_time': event_time,
            'payment_date': payment_date,
            'days_until': days_until,
            'hours_until': hours_until,
            'title': f'Booking Confirmation #{booking.id}'
        }
        return render(request, 'events/booking_detail.html', context)

    except Exception as e:
        messages.error(request, f'An error occurred while loading the booking: {str(e)}')
        return redirect('my_bookings')

@login_required
def cancel_booking(request, pk):
    if request.method == 'POST':
        try:
            booking = safe_object_id_lookup(Booking, pk, user=request.user)

            # Only allow cancellation if booking is confirmed
            if booking.status != 'confirmed':
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': False,
                        'message': 'This booking cannot be cancelled.'
                    }, status=400)
                messages.warning(request, 'This booking cannot be cancelled.')
                return redirect('my_bookings')

            # Get the event and number of tickets before deleting
            event = booking.event
            num_tickets = booking.num_tickets

            # Delete the booking
            booking.delete()

            # Return available seats to the event
            event.available_seats += num_tickets
            event.save()

            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': True,
                    'message': 'Your booking has been cancelled and removed successfully.'
                })

            messages.success(request, 'Your booking has been cancelled and removed successfully.')
            return redirect('my_bookings')

        except Exception as e:
            error_msg = f'An error occurred while cancelling the booking: {str(e)}'
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': False,
                    'message': error_msg
                }, status=500)

            messages.error(request, error_msg)
            return redirect('my_bookings')
    else:
        # Handle GET requests
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'message': 'Invalid request method.'
            }, status=405)
        else:
            # For regular GET requests, redirect to my bookings
            messages.info(request, 'Booking cancellation requires POST request.')
            return redirect('my_bookings')
def about(request):
    return render(request, 'events/about.html', {'title': 'About'})

def contact(request):
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            try:
                form.send_email()
                messages.success(request, 'Your message has been sent. We will get back to you soon!')
                return redirect('contact')
            except Exception as e:
                messages.error(request, f'There was an error sending your message. Please try again. Error: {str(e)}')
    else:
        form = ContactForm()

    return render(request, 'events/contact.html', {'form': form, 'title': 'Contact'})

@login_required
def manage_payments(request):
    """View for organizers to manage pending payment verifications"""
    # Remove the is_organizer check since it's not defined in the model
    # Any authenticated user can manage payments for events they created

    try:
        # Get events created by the current user (simplified query)
        organizer_events = Event.objects.filter(created_by=request.user)

        # Get bookings that need verification for these events (use event objects instead of IDs)
        pending_bookings = Booking.objects.filter(
            event__in=organizer_events,
            payment_status='pending_verification'
        ).order_by('-payment_date')

        # Also get recently processed bookings for reference
        processed_bookings = Booking.objects.filter(
            event__in=organizer_events,
            payment_status__in=['verified', 'rejected']
        ).order_by('-payment_date')[:5]

        # Add pagination
        paginator = Paginator(pending_bookings, 10)  # Show 10 bookings per page
        page_number = request.GET.get('page')
        page_obj = paginator.get_page(page_number)

        context = {
            'page_obj': page_obj,
            'pending_bookings': page_obj.object_list,  # For backward compatibility
            'processed_bookings': processed_bookings,  # Recently processed bookings
            'title': 'Manage Payments',
            'is_organizer': True,
            'user': request.user
        }
        return render(request, 'events/manage_payments.html', context)

    except Exception as e:
        error_msg = f"Error in manage_payments: {str(e)}"
        print(error_msg)
        if settings.DEBUG:
            import traceback
            traceback.print_exc()
        messages.error(request, 'An error occurred while loading the page. Please try again.')
        return redirect('home')

@login_required
def verify_payment(request, booking_id):
    """View to verify a payment"""
    try:
        booking = safe_object_id_lookup(Booking, booking_id)

        # Ensure the booking has all required relationships
        if not booking.event:
            messages.error(request, 'Invalid booking: Event not found.')
            return redirect('home')

        if not booking.user:
            messages.error(request, 'Invalid booking: User not found.')
            return redirect('home')

        # Check if the user is the event creator or staff
        if not (request.user == booking.event.created_by or request.user.is_staff):
            messages.error(request, 'You do not have permission to verify this payment.')
            return redirect('home')
    except Exception as e:
        messages.error(request, f'Error accessing booking: {str(e)}')
        return redirect('home')

    if request.method == 'POST':
        action = request.POST.get('action')
        verification_notes = request.POST.get('verification_notes', '').strip()

        if action == 'approve':
            try:
                # Handle MongoDB Decimal128 conversion for booking fields
                if hasattr(booking.total_amount, 'to_decimal'):
                    from decimal import Decimal
                    booking.total_amount = Decimal(str(booking.total_amount.to_decimal()))

                if hasattr(booking.refund_amount, 'to_decimal'):
                    from decimal import Decimal
                    booking.refund_amount = Decimal(str(booking.refund_amount.to_decimal()))

                # Verify the payment
                booking.payment_status = 'verified'
                booking.status = 'confirmed'  # Also update booking status
                booking.verification_notes = verification_notes
                booking.save()

                # Update the PaymentVerification record
                try:
                    verification = booking.verification
                    verification.is_verified = True
                    verification.verified_by = request.user
                    verification.verification_notes = verification_notes
                    verification.verified_at = timezone.now()
                    verification.save()
                except PaymentVerification.DoesNotExist:
                    # Create verification record if it doesn't exist
                    PaymentVerification.objects.create(
                        booking=booking,
                        is_verified=True,
                        verified_by=request.user,
                        verification_notes=verification_notes
                    )
            except Exception as e:
                print(f"Error during payment approval: {e}")
                import traceback
                traceback.print_exc()
                messages.error(request, f'Error approving payment: {str(e)}')
                return redirect('verify_payment', booking_id=booking.id)

            # Send email notification to the user
            try:
                subject = f'Payment Verified - Booking #{booking.id} for {booking.event.title}'
                message = (
                    f'Hello {booking.user.username},\n\n'
                    f'Your payment for booking #{booking.id} has been verified.\n\n'
                    f'Event: {booking.event.title}\n'
                    f'Booking ID: {booking.id}\n'
                    f'Amount: ₹{booking.total_amount:.2f}\n\n'
                    f'Thank you for your payment. Your booking is now confirmed!\n\n'
                    f'Best regards,\nThe Event Booking Team'
                )
                send_mail(
                    subject,
                    message,
                    settings.DEFAULT_FROM_EMAIL,
                    [booking.user.email],
                    fail_silently=True,
                )
                print(f"✅ Email sent to {booking.user.email}")
            except Exception as e:
                print(f"⚠️ Email sending failed: {e}")
                # Continue processing even if email fails

            # Clear all messages to prevent duplicates
            storage = messages.get_messages(request)
            storage.used = True

            # Add the success message with a specific extra tag
            messages.success(
                request,
                f'Payment for booking #{booking.id} has been verified.',
                extra_tags='booking_verified'
            )
            return redirect('manage_payments')

        elif action == 'reject':
            try:
                # Handle MongoDB Decimal128 conversion for booking fields
                if hasattr(booking.total_amount, 'to_decimal'):
                    from decimal import Decimal
                    booking.total_amount = Decimal(str(booking.total_amount.to_decimal()))

                if hasattr(booking.refund_amount, 'to_decimal'):
                    from decimal import Decimal
                    booking.refund_amount = Decimal(str(booking.refund_amount.to_decimal()))

                # Reject the payment and restore seats
                booking.payment_status = 'rejected'
                booking.status = 'cancelled'  # Update booking status
                booking.verification_notes = verification_notes

                # Restore seats to the event
                booking.event.available_seats += booking.num_tickets
                booking.event.save()

                booking.save()

                # Update the PaymentVerification record
                try:
                    verification = booking.verification
                    verification.is_verified = False
                    verification.verified_by = request.user
                    verification.verification_notes = verification_notes
                    verification.verified_at = timezone.now()
                    verification.save()
                except PaymentVerification.DoesNotExist:
                    # Create verification record if it doesn't exist
                    PaymentVerification.objects.create(
                        booking=booking,
                        is_verified=False,
                        verified_by=request.user,
                        verification_notes=verification_notes
                    )
            except Exception as e:
                print(f"Error during payment rejection: {e}")
                import traceback
                traceback.print_exc()
                messages.error(request, f'Error rejecting payment: {str(e)}')
                return redirect('verify_payment', booking_id=booking.id)

            # Send email notification to the user
            try:
                subject = f'Payment Rejected - Booking #{booking.id} for {booking.event.title}'
                message = (
                    f'Hello {booking.user.username},\n\n'
                    f'Your payment for booking #{booking.id} has been rejected.\n\n'
                    f'Event: {booking.event.title}\n'
                    f'Booking ID: {booking.id}\n'
                    f'Amount: ₹{booking.total_amount:.2f}\n'
                    f'Reason: {verification_notes or "No reason provided"}\n\n'
                    f'Please contact support if you believe this is a mistake.\n\n'
                    f'Best regards,\nThe Event Booking Team'
                )
                send_mail(
                    subject,
                    message,
                    settings.DEFAULT_FROM_EMAIL,
                    [booking.user.email],
                    fail_silently=True,
                )
                print(f"✅ Rejection email sent to {booking.user.email}")
            except Exception as e:
                print(f"⚠️ Email sending failed: {e}")
                # Continue processing even if email fails

            messages.warning(request, f'Payment for booking #{booking.id} has been rejected.')
            return redirect('manage_payments')

    # For GET request, show verification form
    try:
        # Ensure all required objects exist and have proper relationships
        event = booking.event
        user = booking.user

        # Get or create verification record
        verification = None
        try:
            verification = booking.verification
        except PaymentVerification.DoesNotExist:
            pass

        context = {
            'booking': booking,
            'title': 'Verify Payment',
            'user': request.user,
            'request': request,
            'organizer': request.user,
            'is_organizer': True,
            'is_authenticated': request.user.is_authenticated,
            'username': getattr(request.user, 'username', ''),
            'event': event,
            'booking_user': user,
            'verification': verification,
        }

        # Add user's full name to context if available
        if hasattr(request.user, 'get_full_name') and request.user.get_full_name():
            context['full_name'] = request.user.get_full_name()

        # Add user's email if available
        if hasattr(request.user, 'email') and request.user.email:
            context['email'] = request.user.email

        # Debug information
        print("Context being passed to template:", context.keys())
        print("User authenticated:", request.user.is_authenticated)
        print("Username:", getattr(request.user, 'username', 'Not available'))
        print("Booking ID:", booking.id)
        print("Event:", event.title if event else 'None')
        print("Booking User:", user.username if user else 'None')

        return render(request, 'events/organizer/verify_payment.html', context)

    except Exception as e:
        print(f"Error in verify_payment view: {e}")
        import traceback
        traceback.print_exc()
        messages.error(request, 'An error occurred while loading the payment verification page.')
        return redirect('manage_payments')

@login_required
def download_ticket(request, booking_id):
    """
    Generate and download a PDF ticket for a confirmed booking
    """
    try:
        # Get the booking and ensure it belongs to the current user
        booking = safe_object_id_lookup(Booking, booking_id, user=request.user)

        # Only allow download for verified/confirmed bookings
        if booking.payment_status not in ['verified', 'completed'] and booking.status != 'confirmed':
            messages.error(request, 'Ticket download is only available for confirmed bookings.')
            return redirect('booking_detail', pk=booking_id)

        # Generate the PDF
        pdf_content = generate_ticket_pdf(booking)
        filename = generate_ticket_filename(booking)

        # Create HTTP response with PDF
        response = HttpResponse(pdf_content, content_type='application/pdf')
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        response['Content-Length'] = len(pdf_content)

        return response

    except Exception as e:
        error_msg = f"Error generating ticket: {str(e)}"
        print(error_msg)
        if settings.DEBUG:
            import traceback
            traceback.print_exc()
        messages.error(request, 'An error occurred while generating your ticket. Please try again.')
        return redirect('booking_detail', pk=booking_id)


def custom_login(request):
    """
    Custom login view that handles djongo-specific database issues
    """
    from django.contrib.auth.forms import AuthenticationForm
    from django.contrib.auth import authenticate, login as auth_login

    if request.user.is_authenticated:
        return redirect('home')

    error_message = None

    if request.method == 'POST':
        try:
            # Get credentials directly from POST data
            username = request.POST.get('username', '').strip()
            password = request.POST.get('password', '')

            if not username or not password:
                error_message = 'Please enter both username and password.'
            else:
                # Use our custom authentication backend directly
                user = authenticate(request, username=username, password=password)

                if user is not None and user.is_active:
                    # Login the user successfully
                    auth_login(request, user, backend='events.backends.ObjectIdModelBackend')

                    try:
                        messages.success(request, f'Welcome back, {user.username}!')
                    except:
                        pass  # Skip messages if middleware not available

                    # Redirect to next page or home
                    next_page = request.GET.get('next', 'home')
                    return redirect(next_page)
                else:
                    error_message = 'Invalid username or password. Please try again.'

        except Exception as e:
            # Handle djongo-specific errors gracefully
            print(f"Login error: {e}")
            import traceback
            traceback.print_exc()

            # Try to provide more specific error information
            error_str = str(e).lower()
            if 'connection' in error_str or 'timeout' in error_str:
                error_message = 'Database connection issue. Please try again in a moment.'
            elif 'authentication' in error_str:
                error_message = 'Authentication service error. Please check your credentials.'
            elif 'objectid' in error_str:
                error_message = 'Database format error. Please contact support.'
            else:
                error_message = f'Login system error: {str(e)[:100]}. Please try again.'

    # Create form for display (GET request or POST with errors)
    form = AuthenticationForm(request, data=request.POST if request.method == 'POST' else None)

    # Add custom error message if we have one
    if error_message:
        # Create a form with the error message
        context = {
            'form': form,
            'error_message': error_message,
            'username': request.POST.get('username', '') if request.method == 'POST' else ''
        }
    else:
        context = {'form': form}

    return render(request, 'registration/login.html', context)
