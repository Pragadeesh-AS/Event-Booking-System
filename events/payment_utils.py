import logging
import hashlib
import hmac
import json
from datetime import datetime
from decimal import Decimal
from django.conf import settings
from django.utils import timezone
from .models import Booking, PaymentVerification

logger = logging.getLogger(__name__)

class PaymentGatewayError(Exception):
    """Base exception for payment gateway errors."""
    pass

class PaymentVerificationError(PaymentGatewayError):
    """Raised when payment verification fails."""
    pass

class PaymentProcessor:
    """Handle payment processing and verification."""
    
    def __init__(self, booking):
        self.booking = booking
    
    def initiate_payment(self, payment_method, **kwargs):
        """Initiate a payment for the booking."""
        try:
            # Validate booking
            if self.booking.status != Booking.Status.PENDING:
                raise PaymentGatewayError("Cannot process payment for a non-pending booking")
            
            # Set payment method
            self.booking.payment_method = payment_method
            self.booking.payment_status = Booking.PaymentStatus.PENDING
            self.booking.save(update_fields=['payment_method', 'payment_status'])
            
            # Here you would integrate with a real payment gateway
            # For now, we'll just return a mock payment URL
            return {
                'success': True,
                'payment_url': f'/payment/process/{self.booking.booking_reference}/',
                'payment_id': f'PAY-{self.booking.booking_reference}'
            }
            
        except Exception as e:
            logger.error(f"Error initiating payment: {str(e)}", exc_info=True)
            raise PaymentGatewayError("Failed to initiate payment") from e
    
    def verify_payment(self, payment_data):
        """Verify a payment with the payment gateway."""
        try:
            # In a real implementation, this would verify with the payment gateway
            # For now, we'll simulate a successful verification
            
            # Update booking status
            self.booking.payment_status = Booking.PaymentStatus.PAID
            self.booking.status = Booking.Status.CONFIRMED
            self.booking.payment_date = timezone.now()
            self.booking.payment_id = payment_data.get('payment_id')
            self.booking.payment_transaction_id = payment_data.get('transaction_id')
            self.booking.save(update_fields=[
                'payment_status', 'status', 'payment_date', 
                'payment_id', 'payment_transaction_id'
            ])
            
            return True
            
        except Exception as e:
            logger.error(f"Error verifying payment: {str(e)}", exc_info=True)
            raise PaymentVerificationError("Failed to verify payment") from e
    
    def request_refund(self, amount=None, reason=None):
        """Request a refund for this booking."""
        try:
            if self.booking.payment_status != Booking.PaymentStatus.PAID:
                raise PaymentGatewayError("Cannot refund a payment that hasn't been paid")
                
            refund_amount = Decimal(amount) if amount is not None else self.booking.total_amount
            
            # Update booking status
            self.booking.payment_status = Booking.PaymentStatus.REFUNDED
            self.booking.refund_amount = refund_amount
            self.booking.refund_date = timezone.now()
            self.booking.refund_reference = f'REF-{self.booking.booking_reference}'
            self.booking.save(update_fields=[
                'payment_status', 'refund_amount', 
                'refund_date', 'refund_reference'
            ])
            
            # Here you would call the payment gateway's refund API
            # For now, we'll just log it
            logger.info(f"Refund processed for booking {self.booking.booking_reference}")
            
            return True
            
        except Exception as e:
            logger.error(f"Error processing refund: {str(e)}", exc_info=True)
            raise PaymentGatewayError("Failed to process refund") from e

def verify_payment_signature(payload, signature, secret_key):
    """Verify the signature of a payment webhook payload."""
    try:
        # Sort the payload and create a query string
        sorted_payload = '&'.join([f"{k}={v}" for k, v in sorted(payload.items())])
        
        # Create HMAC signature
        hmac_obj = hmac.new(
            key=secret_key.encode(),
            msg=sorted_payload.encode(),
            digestmod=hashlib.sha256
        )
        
        generated_signature = hmac_obj.hexdigest()
        
        # Compare signatures
        return hmac.compare_digest(generated_signature, signature)
        
    except Exception as e:
        logger.error(f"Error verifying payment signature: {str(e)}", exc_info=True)
        return False

def handle_payment_webhook(payload, signature):
    """Handle incoming payment webhook."""
    try:
        # Verify the webhook signature
        if not verify_payment_signature(payload, signature, settings.PAYMENT_WEBHOOK_SECRET):
            logger.error("Invalid payment webhook signature")
            return False
        
        # Process the webhook based on the event type
        event_type = payload.get('event')
        booking_reference = payload.get('booking_reference')
        
        if not booking_reference:
            logger.error("No booking reference in webhook payload")
            return False
        
        try:
            booking = Booking.objects.get(booking_reference=booking_reference)
        except Booking.DoesNotExist:
            logger.error(f"Booking {booking_reference} not found")
            return False
        
        processor = PaymentProcessor(booking)
        
        if event_type == 'payment.succeeded':
            return processor.verify_payment({
                'payment_id': payload.get('payment_id'),
                'transaction_id': payload.get('transaction_id')
            })
        elif event_type == 'payment.refunded':
            return processor.request_refund(
                amount=payload.get('amount'),
                reason=payload.get('reason')
            )
        else:
            logger.warning(f"Unhandled webhook event type: {event_type}")
            return False
            
    except Exception as e:
        logger.error(f"Error processing payment webhook: {str(e)}", exc_info=True)
        return False
