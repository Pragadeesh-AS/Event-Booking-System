import os
from django import forms
from django.contrib.auth.forms import UserCreationForm, UserChangeForm
from django.core.validators import MinValueValidator, MaxValueValidator
from django.contrib.auth import get_user_model
from .models import Event, Booking, UserProfile, CustomUser
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings

class UserRegisterForm(UserCreationForm):
    email = forms.EmailField(widget=forms.EmailInput(attrs={'class': 'form-control'}))
    first_name = forms.CharField(max_length=30, required=True, widget=forms.TextInput(attrs={'class': 'form-control'}))
    last_name = forms.CharField(max_length=30, required=True, widget=forms.TextInput(attrs={'class': 'form-control'}))

    class Meta:
        model = CustomUser
        fields = ['username', 'first_name', 'last_name', 'email', 'password1', 'password2']
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['password1'].widget.attrs.update({'class': 'form-control'})
        self.fields['password2'].widget.attrs.update({'class': 'form-control'})
        
    def clean_profile_picture(self):
        profile_picture = self.cleaned_data.get('profile_picture', False)
        if profile_picture:
            # Check file size (max 2MB)
            if profile_picture.size > 2 * 1024 * 1024:  # 2MB
                raise forms.ValidationError("Image file too large (maximum 2MB)")
                
            # Check file type
            file_type = profile_picture.content_type.split('/')[0]
            if file_type not in ['image']:
                raise forms.ValidationError("File is not an image")
                
            # Check file extension
            valid_extensions = ['.jpg', '.jpeg', '.png', '.gif']
            ext = os.path.splitext(profile_picture.name)[1].lower()
            if ext not in valid_extensions:
                raise forms.ValidationError("Unsupported file extension. Please upload a JPG, PNG, or GIF image.")
                
        return profile_picture

class UserUpdateForm(UserChangeForm):
    email = forms.EmailField()
    first_name = forms.CharField(max_length=30, required=True)
    last_name = forms.CharField(max_length=30, required=True)
    password = None  # Remove the password field

    class Meta:
        model = CustomUser
        fields = ['username', 'first_name', 'last_name', 'email']

class UserProfileForm(forms.ModelForm):
    remove_profile_picture = forms.BooleanField(
        required=False,
        initial=False,
        label='Remove current profile picture',
        widget=forms.CheckboxInput(attrs={
            'class': 'form-check-input',
            'id': 'remove_profile_picture',
            'onchange': 'toggleRemovePicture(this)'
        })
    )
    
    class Meta:
        model = UserProfile
        fields = ['phone', 'address', 'bio', 'profile_picture']
        labels = {
            'phone': 'Phone Number',
            'bio': 'About Me',
            'profile_picture': 'Max size: 2MB. Allowed formats: JPG, PNG, GIF'
        }
        help_texts = {
            'phone': 'Enter your phone number with country code',
            'bio': 'Tell us a bit about yourself',
            'profile_picture': 'Max size: 2MB. Allowed formats: JPG, PNG, GIF'
        }
        widgets = {
            'phone': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'e.g., +1234567890',
                'maxlength': '15'
            }),
            'address': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Enter your full address',
                'maxlength': '255'
            }),
            'bio': forms.Textarea(attrs={
                'class': 'form-control',
                'rows': 4,
                'placeholder': 'Tell us about yourself...'
            }),
            'profile_picture': forms.FileInput(attrs={
                'class': 'form-control d-none',
                'id': 'profile-picture-upload',
                'accept': 'image/jpeg,image/png,image/gif',
                'onchange': 'previewImage(this)'
            })
        }
    
    def clean_profile_picture(self):
        profile_picture = self.cleaned_data.get('profile_picture', False)
        if profile_picture:
            # Check file size (2MB max)
            if profile_picture.size > 2 * 1024 * 1024:  # 2MB
                raise forms.ValidationError("Image file too large (maximum 2MB)")
            
            # Check file type
            file_type = profile_picture.content_type.split('/')[0]
            if file_type != 'image':
                raise forms.ValidationError("File is not an image")
                
            # Check file extension
            valid_extensions = ['.jpg', '.jpeg', '.png', '.gif']
            import os
            ext = os.path.splitext(profile_picture.name)[1].lower()
            if ext not in valid_extensions:
                raise forms.ValidationError("Unsupported file extension. Please upload a JPG, PNG, or GIF image.")
                
        return profile_picture

class EventForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ['title', 'description', 'location', 'date_time', 'total_seats',
                'price_per_seat', 'image', 'payment_qr_code', 'upi_id']
        widgets = {
            'date_time': forms.DateTimeInput(attrs={'type': 'datetime-local'}),
            'description': forms.Textarea(attrs={'rows': 4}),
            'upi_id': forms.TextInput(attrs={
                'placeholder': 'yourname@upi',
                'class': 'form-control',
            }),
        }

    def clean_date_time(self):
        date_time = self.cleaned_data.get('date_time')
        if date_time and date_time <= timezone.now():
            raise ValidationError("Event date and time must be in the future.")
        return date_time

class BookingForm(forms.ModelForm):
    total_amount = forms.DecimalField(
        required=False,
        widget=forms.HiddenInput(),
        decimal_places=2,
        max_digits=10
    )

    payment_method = forms.ChoiceField(
        required=True,
        choices=[
            ('', 'Select Payment Method'),
            ('upi_id', 'UPI ID'),
            ('scanner', 'QR Code Scanner'),
            ('card', 'Credit/Debit Card'),
            ('bank_transfer', 'Bank Transfer'),
            ('cash', 'Cash'),
            ('other', 'Other')
        ],
        widget=forms.Select(attrs={
            'class': 'form-select',
            'required': True,
            'id': 'payment_method_select'
        })
    )

    # UPI ID field
    upi_id = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter UPI ID (e.g., yourname@paytm)',
            'id': 'upi_id_field'
        })
    )

    # Card details fields
    card_number = forms.CharField(
        required=False,
        max_length=19,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': '1234 5678 9012 3456',
            'id': 'card_number_field',
            'maxlength': '19'
        })
    )

    card_holder_name = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Cardholder Name',
            'id': 'card_holder_name_field'
        })
    )

    card_expiry = forms.CharField(
        required=False,
        max_length=5,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'MM/YY',
            'id': 'card_expiry_field',
            'maxlength': '5'
        })
    )

    card_cvv = forms.CharField(
        required=False,
        max_length=4,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'CVV',
            'id': 'card_cvv_field',
            'maxlength': '4'
        })
    )

    payment_transaction_id = forms.CharField(
        required=True,
        max_length=100,
        widget=forms.TextInput(attrs={
            'class': 'form-control',
            'placeholder': 'Enter transaction/reference number',
            'required': True
        })
    )

    payment_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={
            'class': 'form-control',
            'rows': 2,
            'placeholder': 'Any additional information about your payment'
        })
    )

    class Meta:
        model = Booking
        fields = ['num_tickets', 'total_amount', 'payment_method', 'upi_id', 'card_number', 'card_holder_name', 'card_expiry', 'card_cvv', 'payment_transaction_id', 'payment_notes']
        widgets = {
            'num_tickets': forms.NumberInput(attrs={
                'class': 'form-control form-control-lg',
                'min': 1,
                'step': 1,
                'required': True,
                'aria-label': 'Number of tickets',
                'aria-describedby': 'ticket-help',
            })
        }
        help_texts = {
            'num_tickets': 'Select the number of tickets you want to book.',
        }

    def __init__(self, *args, **kwargs):
        self.event = kwargs.pop('event', None)
        self.user = kwargs.pop('user', None)
        super().__init__(*args, **kwargs)

        if self.event:
            # Set max tickets to the minimum of 10 or available seats
            max_tickets = min(10, self.event.available_seats)

            # Update widget attributes
            self.fields['num_tickets'].widget.attrs.update({
                'min': 1,
                'max': max_tickets,
                'class': 'form-control form-control-lg text-center',
                'style': 'max-width: 100px;',
            })

            # Set validators
            self.fields['num_tickets'].validators = [
                MinValueValidator(1, message='At least 1 ticket is required.'),
                MaxValueValidator(max_tickets, message=f'Maximum {max_tickets} tickets available.')
            ]

            # Set initial values
            if self.data and 'num_tickets' in self.data:
                try:
                    num_tickets = int(self.data.get('num_tickets', 1))
                    num_tickets = max(1, min(max_tickets, num_tickets))
                    self.initial['num_tickets'] = num_tickets
                    self.initial['total_amount'] = num_tickets * self.event.price_per_seat
                except (ValueError, TypeError):
                    pass
            elif self.initial and 'num_tickets' in self.initial:
                # Use initial data if provided
                num_tickets = self.initial['num_tickets']
                num_tickets = max(1, min(max_tickets, num_tickets))
                self.initial['num_tickets'] = num_tickets
                self.initial['total_amount'] = num_tickets * self.event.price_per_seat
            else:
                # Default to 1 ticket
                self.initial['num_tickets'] = 1
                self.initial['total_amount'] = self.event.price_per_seat

    def clean_num_tickets(self):
        num_tickets = self.cleaned_data.get('num_tickets')
        if not num_tickets or num_tickets < 1:
            raise forms.ValidationError('Number of tickets must be at least 1.')

        if self.event and num_tickets > self.event.available_seats:
            raise forms.ValidationError(f'Only {self.event.available_seats} seat(s) available.')

        return num_tickets

    def clean(self):
        cleaned_data = super().clean()
        num_tickets = cleaned_data.get('num_tickets')
        payment_method = cleaned_data.get('payment_method')

        if self.event and num_tickets:
            # Calculate total amount
            total_amount = num_tickets * self.event.price_per_seat
            cleaned_data['total_amount'] = total_amount

            # Update the hidden total_amount field
            if 'total_amount' in self.fields:
                self.fields['total_amount'].initial = total_amount
                if hasattr(self, '_meta') and hasattr(self._meta, 'widgets'):
                    self.fields['total_amount'].widget = forms.HiddenInput(attrs={'value': str(total_amount)})

        # Validate payment method specific fields
        if payment_method == 'upi_id':
            upi_id = cleaned_data.get('upi_id')
            if not upi_id:
                raise forms.ValidationError('UPI ID is required when UPI ID payment method is selected.')
            if '@' not in upi_id:
                raise forms.ValidationError('Please enter a valid UPI ID (e.g., yourname@paytm).')

        elif payment_method == 'scanner':
            # For QR scanner, UPI ID is not required
            # User will scan QR code instead
            pass

        elif payment_method == 'card':
            card_number = cleaned_data.get('card_number')
            card_holder_name = cleaned_data.get('card_holder_name')
            card_expiry = cleaned_data.get('card_expiry')
            card_cvv = cleaned_data.get('card_cvv')

            if not card_number:
                raise forms.ValidationError('Card number is required when card payment method is selected.')
            if not card_holder_name:
                raise forms.ValidationError('Cardholder name is required when card payment method is selected.')
            if not card_expiry:
                raise forms.ValidationError('Card expiry is required when card payment method is selected.')
            if not card_cvv:
                raise forms.ValidationError('CVV is required when card payment method is selected.')

            # Basic card number validation (remove spaces and check length)
            card_number_clean = card_number.replace(' ', '')
            if not card_number_clean.isdigit() or len(card_number_clean) < 13 or len(card_number_clean) > 19:
                raise forms.ValidationError('Please enter a valid card number.')

            # Basic expiry validation (MM/YY format)
            if len(card_expiry) != 5 or card_expiry[2] != '/':
                raise forms.ValidationError('Please enter expiry in MM/YY format.')

            # Basic CVV validation
            if not card_cvv.isdigit() or len(card_cvv) < 3 or len(card_cvv) > 4:
                raise forms.ValidationError('Please enter a valid CVV.')

        return cleaned_data

    def save(self, commit=True):
        booking = super().save(commit=False)
        booking.user = self.user
        booking.event = self.event
        booking.total_amount = self.cleaned_data['total_amount']

        if commit:
            booking.save()
        return booking


class ContactForm(forms.Form):
    name = forms.CharField(max_length=100, widget=forms.TextInput(attrs={
        'class': 'form-control',
        'placeholder': 'Your Name',
        'required': True
    }))
    email = forms.EmailField(widget=forms.EmailInput(attrs={
        'class': 'form-control',
        'placeholder': 'Your Email',
        'required': True
    }))
    subject = forms.CharField(max_length=200, widget=forms.TextInput(attrs={
        'class': 'form-control',
        'placeholder': 'Subject',
        'required': True
    }))
    message = forms.CharField(widget=forms.Textarea(attrs={
        'class': 'form-control',
        'placeholder': 'Your Message',
        'rows': 5,
        'required': True
    }))

    def send_email(self):
        # Send email to the site admin
        subject = f"Contact Form: {self.cleaned_data['subject']}"
        message = f"""
        From: {self.cleaned_data['name']} <{self.cleaned_data['email']}>

        Message:
        {self.cleaned_data['message']}
        """

        send_mail(
            subject=subject,
            message=message.strip(),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=['aspragadeesh75@gmail.com'],  # Hardcoded recipient email
            fail_silently=False,
        )
