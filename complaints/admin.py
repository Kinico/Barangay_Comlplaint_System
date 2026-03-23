from django.contrib import admin
from .models import Complaint, Category

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'created_at']
    search_fields = ['name']

@admin.register(Complaint)
class ComplaintAdmin(admin.ModelAdmin):
    list_display = ['tracking_code', 'category', 'status', 'is_spam', 'created_at']
    list_filter = ['status', 'category', 'is_spam', 'created_at']
    search_fields = ['tracking_code', 'description', 'location']