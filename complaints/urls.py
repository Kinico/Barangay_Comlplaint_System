from django.urls import path
from . import views

urlpatterns = [
    # Auth URLs
    path('', views.home, name='home'),
    path('login/', views.login_view, name='login'),
    path('register/', views.register, name='register'),
    path('logout/', views.logout_view, name='logout'),
    
    # Complaint URLs - Main pages for regular users
    path('submit/', views.submit_complaint, name='submit_complaint'),
    path('track/', views.track_complaint, name='track_complaint'),
    path('success/<str:tracking_code>/', views.complaint_success, name='complaint_success'),
    
    # Admin URLs (staff only)
    path('admin-dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('update-status/<int:complaint_id>/', views.update_complaint_status, name='update_status'),
    path('make-admin/', views.make_admin, name='make_admin'),
    
    # Category Management (admin only)
    path('categories/', views.manage_categories, name='manage_categories'),
    
    # Export URLs (admin only)
    path('export/excel/', views.export_complaints_excel, name='export_complaints_excel'),
    path('export/csv/', views.export_complaints_csv, name='export_complaints_csv'),
    path('export/pdf/', views.export_complaints_pdf, name='export_complaints_pdf'),
    
    # 🤖 ML Spam Detection URLs
    path('train-ml/', views.train_ml_model, name='train_ml_model'),
    path('review-spam/', views.review_spam, name='review_spam'),
]