from django.db import models
from django.contrib.auth.models import User
import random
import string

def generate_tracking_code():
    """Generate a unique 8-character tracking code"""
    while True:
        code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
        if not Complaint.objects.filter(tracking_code=code).exists():
            return code

class Category(models.Model):
    name = models.CharField(max_length=50)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.name
    
    class Meta:
        verbose_name_plural = "Categories"

class Complaint(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('in_progress', 'In Progress'),
        ('resolved', 'Resolved'),
        ('rejected', 'Rejected'),
    ]
    
    tracking_code = models.CharField(max_length=8, unique=True, default=generate_tracking_code, editable=False)
    submitted_by = models.ForeignKey(User, on_delete=models.CASCADE, null=True, blank=True, related_name='complaints')
    category = models.ForeignKey(Category, on_delete=models.SET_NULL, null=True, related_name='complaints')
    description = models.TextField()
    location = models.CharField(max_length=200)
    image = models.ImageField(upload_to='complaints/', blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Spam Detection Fields
    is_spam = models.BooleanField(default=False, help_text="Marked as spam by ML detection")
    spam_confidence = models.FloatField(default=0.0, help_text="Spam confidence score (0-1)")
    reviewed_by_admin = models.BooleanField(default=False, help_text="Admin has reviewed spam flag")
    manually_deleted = models.BooleanField(default=False, help_text="Manually deleted as spam by admin")
    spam_detection_method = models.CharField(max_length=20, default='ml', help_text="Method used: 'ml' or 'rule'")
    
    def __str__(self):
        return f"{self.tracking_code} - {self.category}"