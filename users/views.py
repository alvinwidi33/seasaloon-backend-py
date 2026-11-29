import uuid
import os
from django.shortcuts import get_object_or_404, render
from rest_framework.response import Response
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from django.contrib.auth.backends import ModelBackend
from config import settings 
from .models import User,Customer, Admin
from .serializers import (
    RegisterSerializer, UserSerializer, CustomerSerializerPost, CustomerSerializerGet,
    AdminSerializerPost, AdminSerializerGet)
from django.db.models import Q
from django.http import JsonResponse
from django.contrib.auth import logout, authenticate
from rest_framework import status, generics
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.authentication import TokenAuthentication
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags
from rest_framework.views import APIView
from django.urls import reverse
from.permission import is_admin

from django.db import transaction

class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            user = serializer.save()
            user.verification_token = str(uuid.uuid4())
            user.save(update_fields=['verification_token'])

            customer_serializer = CustomerSerializerPost(
                data={'user': user.user_id, 'status': 'Not Member'}
            )
            customer_serializer.is_valid(raise_exception=True)
            customer_serializer.save()

        verification_url = request.build_absolute_uri(
            reverse('verify-email', kwargs={'token': user.verification_token})
        )
        html_message = render_to_string('email.html', {
            'user': user,
            'verification_url': verification_url,
        })
        send_mail(
            'Verifikasi Akun SEA Salon',
            strip_tags(html_message),
            settings.DEFAULT_FROM_EMAIL,
            [user.email],
            html_message=html_message,
        )

        return Response({
            "user": RegisterSerializer(user, context=self.get_serializer_context()).data,
            "customer": customer_serializer.data,
            "message": "Berhasil Registrasi, silakan buka email Anda untuk verifikasi",
        }, status=status.HTTP_201_CREATED)

class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    def get(self, request, token, format=None):
        user = get_object_or_404(User, verification_token=token)
        if user.is_verified:
            return Response({'message': 'Akun sudah diverifikasi'}, status=status.HTTP_400_BAD_REQUEST)
        user.is_verified = True
        user.verification_token = None
        user.save()
        return render(request, 'verified.html')
    
class EmailOrUsernameModelBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if not username or not password:
            return None
        try:
            if '@' in username:
                user = User.objects.get(email__iexact=username)
            else:
                user = User.objects.get(username=username)
        except User.DoesNotExist:
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

class CustomObtainAuthToken(ObtainAuthToken):
    def post(self, request, *args, **kwargs):
        username_or_email = request.data.get('username_or_email')
        password = request.data.get('password')
        user = EmailOrUsernameModelBackend().authenticate(request, username=username_or_email, password=password)

        if user is not None:
            if not user.is_verified:
                return Response({'error': 'User is not verified.'}, status=status.HTTP_403_FORBIDDEN)
            token, created = Token.objects.get_or_create(user=user)
            user_serializer = UserSerializer(user, many=False)
            return Response({'token': token.key, 'user': user_serializer.data})
        else:
            return Response({'error': 'Invalid credentials.'}, status=status.HTTP_400_BAD_REQUEST)
        
@api_view(['POST'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def logout(request):
    request.user.auth_token.delete()
    return Response({"message": "Logout successful"}, status=status.HTTP_200_OK)

@api_view(['GET'])
@authentication_classes([TokenAuthentication])
@permission_classes([is_admin])
def get_list_user(request):
    users = User.objects.all()

    search = request.query_params.get('search')
    if search:
        users = users.filter(
            Q(full_name__icontains=search) |
            Q(username__icontains=search) |
            Q(role__iexact=search)
        )

    serializer = UserSerializer(users, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)

@api_view(['GET'])
@authentication_classes([TokenAuthentication])
@permission_classes([IsAuthenticated])
def get_current_user(request):
    user = request.user
    try:
        if user.role == "Customer":
            serializer = CustomerSerializerGet(Customer.objects.get(user=user))
        elif user.role == "Admin":
            serializer = AdminSerializerGet(Admin.objects.get(user=user))
        else:
            serializer = UserSerializer(user)
    except (Customer.DoesNotExist, Admin.DoesNotExist):
        serializer = UserSerializer(user)

    return Response(serializer.data, status=status.HTTP_200_OK)

@api_view(['PATCH'])
@authentication_classes([TokenAuthentication])
@permission_classes([is_admin])  
def update_user_status(request, customer_id):
    try:
        customer = Customer.objects.get(customer_id=customer_id)
    except Customer.DoesNotExist:
        return Response({"message": "Customer not found"}, status=status.HTTP_404_NOT_FOUND)

    serializer = CustomerSerializerPost(customer, data=request.data, partial=True)
    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@authentication_classes([TokenAuthentication])
@permission_classes([is_admin])
def get_list_customer(request):
    customers = Customer.objects.select_related('user').order_by('user__full_name')

    search = request.query_params.get('search')
    if search:
        customers = customers.filter(
            Q(user__full_name__icontains=search) |
            Q(user__username__icontains=search)
        )

    is_verified = request.query_params.get('is_verified')
    if is_verified is not None:
        customers = customers.filter(is_verified=is_verified.lower() == 'true')

    serializer = CustomerSerializerGet(customers, many=True)
    return Response(serializer.data, status=status.HTTP_200_OK)