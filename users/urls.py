from django.urls import path
from .views import *

urlpatterns = [
    path('', get_list_user),
    path('register/', RegisterView.as_view(), name='register'),
    path('login/', CustomObtainAuthToken.as_view(), name='login'),
    path('logout/', logout, name='logout'),
    path('verify-email/<str:token>/', VerifyEmailView.as_view(), name='verify-email'),
    path('me/', get_current_user, name='current-user'),
    path('customers/', get_list_customer),
    path('status/<str:customer_id>/', update_user_status),
]