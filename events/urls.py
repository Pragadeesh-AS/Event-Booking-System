from django.urls import path
from . import views
from django.contrib.auth import views as auth_views

urlpatterns = [
    # Home and about
    path('', views.home, name='home'),
    path('test/', views.test_page, name='test_page'),
    path('about/', views.about, name='about'),
    path('contact/', views.contact, name='contact'),

    # Event URLs
    path('events/', views.EventListView.as_view(), name='event_list'),
    path('event/new/', views.create_event, name='event_create'),  # Moved before the pk pattern
    path('event/<str:pk>/', views.event_detail, name='event_detail'),
    path('event/<str:pk>/book/', views.direct_booking, name='direct_booking'),  # Direct booking URL
    path('event/<str:pk>/payment-method/', views.booking_payment_method, name='booking_payment_method'),

    path('event/<str:pk>/update/', views.update_event, name='event_update'),
    path('event/<str:pk>/delete/', views.delete_event, name='event_delete'),

    # Booking URLs
    path('bookings/', views.my_bookings, name='my_bookings'),
    path('booking/<str:pk>/', views.booking_detail, name='booking_detail'),
    path('booking/<str:pk>/confirmation/', views.booking_confirmation, name='booking_confirmation'),
    path('bookings/<str:pk>/cancel/', views.cancel_booking, name='cancel_booking'),
    path('booking/<str:booking_id>/payment/', views.process_payment, name='process_payment'),
    path('booking/<str:booking_id>/download-ticket/', views.download_ticket, name='download_ticket'),

    # Payment Management URLs
    path('manage-payments/', views.manage_payments, name='manage_payments'),
    path('verify-payment/<str:booking_id>/', views.verify_payment, name='verify_payment'),

    # User authentication URLs
    path('register/', views.register, name='register'),
    path('login/', views.custom_login, name='login'),  # Use custom login view
    path('logout/', auth_views.LogoutView.as_view(template_name='registration/logout.html'), name='logout'),

    # Profile URLs
    path('profile/', views.profile, name='profile'),

    # Password change URLs
    path('password-change/',
         auth_views.PasswordChangeView.as_view(template_name='registration/password_change.html'),
         name='password_change'),
    path('password-change/done/',
         auth_views.PasswordChangeDoneView.as_view(template_name='registration/password_change_done.html'),
         name='password_change_done'),

    # Password reset URLs
    path('password-reset/',
         auth_views.PasswordResetView.as_view(template_name='registration/password_reset.html'),
         name='password_reset'),
    path('password-reset/done/',
         auth_views.PasswordResetDoneView.as_view(template_name='registration/password_reset_done.html'),
         name='password_reset_done'),
    path('password-reset-confirm/<uidb64>/<token>/',
         auth_views.PasswordResetConfirmView.as_view(template_name='registration/password_reset_confirm.html'),
         name='password_reset_confirm'),
    path('password-reset-complete/',
         auth_views.PasswordResetCompleteView.as_view(template_name='registration/password_reset_complete.html'),
         name='password_reset_complete'),
]
