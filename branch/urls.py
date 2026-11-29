from django.contrib import admin
from django.urls import path
from .views import *

urlpatterns = [
    path('', get_list_branch),
    path('add/', add_branch),
    path('<str:id>/', get_branch_detail),
    path('<str:id>/update/', update_branch),
]