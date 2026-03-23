from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.models import User
from django.contrib.auth import authenticate, login, logout
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta
import json
import csv
from django.http import HttpResponse
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch

from .models import Complaint, Category
from .forms import ComplaintForm
from ml_spam.ml_models import spam_ml

# 🔐 AUTHENTICATION VIEWS
def home(request):
    """Login page - redirects based on user type"""
    if request.user.is_authenticated:
        if request.user.is_staff:
            return redirect('admin_dashboard')
        else:
            return redirect('submit_complaint')
    return render(request, 'complaints/index.html')

def login_view(request):
    """Handle login with email"""
    if request.method == "POST":
        email = request.POST['email']
        password = request.POST['password']
        
        try:
            user_obj = User.objects.get(email=email)
            username = user_obj.username
            
            user = authenticate(request, username=username, password=password)
            
            if user is not None:
                login(request, user)
                messages.success(request, f"Welcome back, {user.first_name}!")
                if user.is_staff:
                    return redirect('admin_dashboard')
                else:
                    return redirect('submit_complaint')
            else:
                messages.error(request, "Invalid email or password")
        except User.DoesNotExist:
            messages.error(request, "No account found with this email")
    
    return render(request, 'complaints/index.html')

def register(request):
    """Register new user with email as login"""
    if request.method == "POST":
        first_name = request.POST['first_name']
        last_name = request.POST['last_name']
        email = request.POST['email']
        password = request.POST['password']
        confirm_password = request.POST.get('confirm_password', '')
        
        if password != confirm_password:
            messages.error(request, "Passwords do not match")
            return redirect('register')
        
        if User.objects.filter(email=email).exists():
            messages.error(request, "Email already registered")
            return redirect('register')
        
        base_username = email.split('@')[0]
        username = base_username
        counter = 1
        
        while User.objects.filter(username=username).exists():
            username = f"{base_username}{counter}"
            counter += 1
        
        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name
        )
        
        messages.success(request, "Registration successful! Please login with your email.")
        return redirect('home')
    
    return render(request, 'complaints/register.html')

def logout_view(request):
    """Log out user"""
    logout(request)
    messages.success(request, "Logged out successfully")
    return redirect('home')

# 📝 COMPLAINT VIEWS (ALL require login)
@login_required(login_url='home')
def submit_complaint(request):
    """Submit a complaint with ML spam detection"""
    if request.method == "POST":
        form = ComplaintForm(request.POST, request.FILES)
        if form.is_valid():
            complaint = form.save(commit=False)
            complaint.submitted_by = request.user
            
            # Run spam detection
            complaint_text = f"{complaint.description} {complaint.location}"
            is_spam, confidence = spam_ml.predict(complaint_text)
            
            complaint.is_spam = is_spam
            complaint.spam_confidence = confidence
            complaint.spam_detection_method = 'ml' if spam_ml.is_trained else 'rule'
            complaint.save()
            
            if is_spam:
                messages.warning(
                    request,
                    f'⚠️ Your complaint has been flagged for review.\nTracking Code: {complaint.tracking_code}'
                )
            else:
                messages.success(
                    request,
                    f'✅ Complaint submitted successfully!\nTracking Code: {complaint.tracking_code}'
                )
            
            return redirect('complaint_success', tracking_code=complaint.tracking_code)
    else:
        form = ComplaintForm()
    
    return render(request, 'complaints/submit_complaint.html', {'form': form})

@login_required(login_url='home')
def complaint_success(request, tracking_code):
    """Show success page with tracking code"""
    complaint = get_object_or_404(Complaint, tracking_code=tracking_code)
    if complaint.submitted_by != request.user and not request.user.is_staff:
        messages.error(request, "You don't have permission to view this complaint")
        return redirect('submit_complaint')
    return render(request, 'complaints/complaint_success.html', {'complaint': complaint})

@login_required(login_url='home')
def track_complaint(request):
    """Track complaint status"""
    if request.method == "POST":
        tracking_code = request.POST.get('tracking_code', '').upper().strip()
        try:
            complaint = Complaint.objects.get(tracking_code=tracking_code)
            if complaint.submitted_by == request.user or request.user.is_staff:
                return render(request, 'complaints/track_result.html', {'complaint': complaint})
            else:
                messages.error(request, 'You can only track your own complaints.')
        except Complaint.DoesNotExist:
            messages.error(request, 'No complaint found with this tracking code.')
    
    return render(request, 'complaints/track_complaint.html')

# 👑 ADMIN VIEWS (Staff only)
@login_required(login_url='home')
def admin_dashboard(request):
    """Admin dashboard with charts and search"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied. Admin only.')
        return redirect('submit_complaint')
    
    # Get search query
    search_query = request.GET.get('search', '')
    date_range = request.GET.get('date_range', 'all')
    
    complaints = Complaint.objects.all().order_by('-created_at')
    
    # Apply date filter
    if date_range == 'today':
        complaints = complaints.filter(created_at__date=timezone.now().date())
    elif date_range == 'week':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=7))
    elif date_range == 'month':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=30))
    elif date_range == 'year':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=365))
    
    # Apply search filter
    if search_query:
        complaints = complaints.filter(
            Q(tracking_code__icontains=search_query) |
            Q(category__name__icontains=search_query) |
            Q(location__icontains=search_query) |
            Q(description__icontains=search_query) |
            Q(submitted_by__first_name__icontains=search_query) |
            Q(submitted_by__last_name__icontains=search_query) |
            Q(submitted_by__email__icontains=search_query)
        )
    
    # Statistics
    total_complaints = complaints.count()
    pending_count = complaints.filter(status='pending').count()
    resolved_count = complaints.filter(status='resolved').count()
    in_progress_count = complaints.filter(status='in_progress').count()
    spam_count = complaints.filter(is_spam=True).count()
    pending_review = complaints.filter(is_spam=True, reviewed_by_admin=False).count()
    
    # ML Model stats
    ml_trained = spam_ml.is_trained
    ml_accuracy = spam_ml.training_accuracy if hasattr(spam_ml, 'training_accuracy') else 0
    
    # 📊 CHART DATA
    # Status Chart
    status_data = {
        'labels': ['Pending', 'In Progress', 'Resolved', 'Rejected'],
        'data': [
            complaints.filter(status='pending').count(),
            complaints.filter(status='in_progress').count(),
            complaints.filter(status='resolved').count(),
            complaints.filter(status='rejected').count(),
        ]
    }
    
    # Category Chart
    categories = complaints.values('category__name').annotate(count=Count('category__name'))
    category_data = {
        'labels': [cat['category__name'] or 'Uncategorized' for cat in categories],
        'data': [cat['count'] for cat in categories]
    }
    
    # Time Chart (Last 7 days)
    last_7_days = []
    daily_counts = []
    
    for i in range(6, -1, -1):
        date = timezone.now().date() - timedelta(days=i)
        last_7_days.append(date.strftime('%b %d'))
        count = complaints.filter(created_at__date=date).count()
        daily_counts.append(count)
    
    time_data = {
        'labels': last_7_days,
        'data': daily_counts
    }
    
    context = {
        'complaints': complaints,
        'total_complaints': total_complaints,
        'pending_count': pending_count,
        'resolved_count': resolved_count,
        'in_progress_count': in_progress_count,
        'spam_count': spam_count,
        'pending_review': pending_review,
        'ml_trained': ml_trained,
        'ml_accuracy': f"{ml_accuracy:.1%}" if ml_accuracy else "Not trained",
        'status_data_json': json.dumps(status_data),
        'category_data_json': json.dumps(category_data),
        'time_data_json': json.dumps(time_data),
        'search_query': search_query,
        'date_range': date_range,
    }
    return render(request, 'complaints/admin_dashboard.html', context)

@login_required(login_url='home')
def update_complaint_status(request, complaint_id):
    """Update complaint status"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied')
        return redirect('submit_complaint')
    
    complaint = get_object_or_404(Complaint, id=complaint_id)
    
    if request.method == "POST":
        new_status = request.POST.get('status')
        complaint.status = new_status
        complaint.save()
        messages.success(request, f'Complaint {complaint.tracking_code} status updated to {new_status}')
    
    return redirect('admin_dashboard')

@login_required(login_url='home')
def make_admin(request):
    """Create new admin account"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied')
        return redirect('submit_complaint')
    
    if request.method == "POST":
        username = request.POST['username']
        email = request.POST['email']
        password = request.POST['password']
        
        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already exists')
        else:
            user = User.objects.create_user(
                username=username,
                email=email,
                password=password,
                is_staff=True
            )
            messages.success(request, f'Admin account created for {username}')
            return redirect('admin_dashboard')
    
    return render(request, 'complaints/make_admin.html')

# 📂 CATEGORY MANAGEMENT
@login_required(login_url='home')
def manage_categories(request):
    """Manage complaint categories"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied')
        return redirect('submit_complaint')
    
    categories = Category.objects.all()
    
    if request.method == "POST":
        action = request.POST.get('action')
        
        if action == 'add':
            name = request.POST.get('name')
            description = request.POST.get('description')
            Category.objects.create(name=name, description=description)
            messages.success(request, f'Category "{name}" added successfully!')
        
        elif action == 'edit':
            cat_id = request.POST.get('category_id')
            category = get_object_or_404(Category, id=cat_id)
            category.name = request.POST.get('name')
            category.description = request.POST.get('description')
            category.save()
            messages.success(request, 'Category updated successfully!')
        
        elif action == 'delete':
            cat_id = request.POST.get('category_id')
            category = get_object_or_404(Category, id=cat_id)
            category.delete()
            messages.success(request, 'Category deleted successfully!')
        
        return redirect('manage_categories')
    
    return render(request, 'complaints/manage_categories.html', {'categories': categories})

# 🤖 ML SPAM DETECTION VIEWS
@login_required(login_url='home')
def train_ml_model(request):
    """Train ML model on reviewed complaints"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied')
        return redirect('submit_complaint')
    
    reviewed_complaints = Complaint.objects.filter(reviewed_by_admin=True)
    
    if reviewed_complaints.count() < 5:
        messages.warning(
            request,
            f'Need at least 5 reviewed complaints to train ML model. '
            f'Currently have {reviewed_complaints.count()}. Please review more complaints first.'
        )
        return redirect('admin_dashboard')
    
    training_data = []
    for complaint in reviewed_complaints:
        text = f"{complaint.description} {complaint.location}"
        is_spam = complaint.manually_deleted or (complaint.is_spam and not complaint.manually_deleted)
        training_data.append({'text': text, 'is_spam': is_spam})
    
    result = spam_ml.train_model(training_data)
    
    if result:
        messages.success(
            request,
            f'✅ ML Model trained successfully!\n'
            f'Accuracy: {result["accuracy"]:.1%}\n'
            f'Samples used: {result["samples"]}'
        )
    else:
        messages.error(request, 'Failed to train ML model. Need more data.')
    
    return redirect('admin_dashboard')

@login_required(login_url='home')
def review_spam(request):
    """Review spam-flagged complaints"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied')
        return redirect('submit_complaint')
    
    spam_complaints = Complaint.objects.filter(is_spam=True, reviewed_by_admin=False).order_by('-spam_confidence')
    
    if request.method == "POST":
        complaint_id = request.POST.get('complaint_id')
        action = request.POST.get('action')
        complaint = get_object_or_404(Complaint, id=complaint_id)
        
        if action == 'approve':
            complaint.is_spam = False
            complaint.reviewed_by_admin = True
            complaint.save()
            messages.success(request, f'Complaint {complaint.tracking_code} marked as legitimate.')
        
        elif action == 'delete':
            complaint.manually_deleted = True
            complaint.reviewed_by_admin = True
            complaint.save()
            messages.success(request, f'Spam complaint {complaint.tracking_code} deleted.')
        
        return redirect('review_spam')
    
    context = {
        'complaints': spam_complaints,
        'spam_count': spam_complaints.count(),
    }
    
    return render(request, 'complaints/review_spam.html', context)

# 📊 EXPORT FUNCTIONS
@login_required(login_url='home')
def export_complaints_excel(request):
    """Export complaints to Excel"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied')
        return redirect('submit_complaint')
    
    date_range = request.GET.get('date_range', 'all')
    complaints = Complaint.objects.all()
    
    # Apply date filter
    if date_range == 'today':
        complaints = complaints.filter(created_at__date=timezone.now().date())
    elif date_range == 'week':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=7))
    elif date_range == 'month':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=30))
    elif date_range == 'year':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=365))
    
    # Create Excel workbook
    wb = Workbook()
    
    # Summary Sheet
    ws_summary = wb.active
    ws_summary.title = "Summary"
    
    ws_summary['A1'] = 'BARANGAY COMPLAINT SYSTEM REPORT'
    ws_summary['A1'].font = Font(size=16, bold=True)
    ws_summary.merge_cells('A1:F1')
    
    ws_summary['A2'] = f'Generated: {timezone.now().strftime("%B %d, %Y %I:%M %p")}'
    ws_summary.merge_cells('A2:F2')
    
    ws_summary.append([])
    ws_summary.append(['STATISTICS'])
    ws_summary.append(['Total Complaints', complaints.count()])
    ws_summary.append(['Pending', complaints.filter(status='pending').count()])
    ws_summary.append(['In Progress', complaints.filter(status='in_progress').count()])
    ws_summary.append(['Resolved', complaints.filter(status='resolved').count()])
    ws_summary.append(['Rejected', complaints.filter(status='rejected').count()])
    ws_summary.append(['Flagged as Spam', complaints.filter(is_spam=True).count()])
    
    # Complaints Sheet
    ws_complaints = wb.create_sheet("All Complaints")
    
    headers = ['Tracking Code', 'Complainant', 'Email', 'Category', 'Description', 
               'Location', 'Status', 'Is Spam', 'Date Submitted', 'Has Image']
    
    for col, header in enumerate(headers, 1):
        cell = ws_complaints.cell(row=1, column=col, value=header)
        cell.font = Font(bold=True)
        cell.fill = PatternFill(start_color="4E73DF", end_color="4E73DF", fill_type="solid")
        cell.font = Font(color="FFFFFF", bold=True)
    
    for row, complaint in enumerate(complaints, 2):
        ws_complaints.cell(row=row, column=1, value=complaint.tracking_code)
        ws_complaints.cell(row=row, column=2, value=str(complaint.submitted_by.get_full_name() or complaint.submitted_by.username) if complaint.submitted_by else 'Anonymous')
        ws_complaints.cell(row=row, column=3, value=complaint.submitted_by.email if complaint.submitted_by else 'N/A')
        ws_complaints.cell(row=row, column=4, value=complaint.category.name if complaint.category else 'Uncategorized')
        ws_complaints.cell(row=row, column=5, value=complaint.description)
        ws_complaints.cell(row=row, column=6, value=complaint.location)
        ws_complaints.cell(row=row, column=7, value=complaint.get_status_display())
        ws_complaints.cell(row=row, column=8, value='Yes' if complaint.is_spam else 'No')
        ws_complaints.cell(row=row, column=9, value=complaint.created_at.strftime('%Y-%m-%d %H:%M'))
        ws_complaints.cell(row=row, column=10, value='Yes' if complaint.image else 'No')
    
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename=complaints_{timezone.now().strftime("%Y%m%d")}.xlsx'
    
    wb.save(response)
    return response

@login_required(login_url='home')
def export_complaints_csv(request):
    """Export complaints to CSV"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied')
        return redirect('submit_complaint')
    
    date_range = request.GET.get('date_range', 'all')
    complaints = Complaint.objects.all()
    
    if date_range == 'today':
        complaints = complaints.filter(created_at__date=timezone.now().date())
    elif date_range == 'week':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=7))
    elif date_range == 'month':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=30))
    elif date_range == 'year':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=365))
    
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename=complaints_{timezone.now().strftime("%Y%m%d")}.csv'
    
    writer = csv.writer(response)
    writer.writerow(['BARANGAY COMPLAINT SYSTEM REPORT'])
    writer.writerow([f'Generated: {timezone.now().strftime("%B %d, %Y %I:%M %p")}'])
    writer.writerow([])
    writer.writerow(['Tracking Code', 'Complainant', 'Email', 'Category', 'Description', 
                     'Location', 'Status', 'Is Spam', 'Date Submitted', 'Has Image'])
    
    for complaint in complaints:
        writer.writerow([
            complaint.tracking_code,
            complaint.submitted_by.get_full_name() or complaint.submitted_by.username if complaint.submitted_by else 'Anonymous',
            complaint.submitted_by.email if complaint.submitted_by else 'N/A',
            complaint.category.name if complaint.category else 'Uncategorized',
            complaint.description,
            complaint.location,
            complaint.get_status_display(),
            'Yes' if complaint.is_spam else 'No',
            complaint.created_at.strftime('%Y-%m-%d %H:%M'),
            'Yes' if complaint.image else 'No'
        ])
    
    return response

@login_required(login_url='home')
def export_complaints_pdf(request):
    """Export complaints to PDF"""
    if not request.user.is_staff:
        messages.error(request, 'Access denied')
        return redirect('submit_complaint')
    
    date_range = request.GET.get('date_range', 'all')
    complaints = Complaint.objects.all()
    
    if date_range == 'today':
        complaints = complaints.filter(created_at__date=timezone.now().date())
    elif date_range == 'week':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=7))
    elif date_range == 'month':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=30))
    elif date_range == 'year':
        complaints = complaints.filter(created_at__gte=timezone.now() - timedelta(days=365))
    
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename=complaints_{timezone.now().strftime("%Y%m%d")}.pdf'
    
    doc = SimpleDocTemplate(response, pagesize=landscape(letter))
    elements = []
    
    styles = getSampleStyleSheet()
    title_style = styles['Heading1']
    title_style.alignment = 1
    
    elements.append(Paragraph("Barangay Complaint System Report", title_style))
    elements.append(Spacer(1, 0.2*inch))
    
    date_style = styles['Normal']
    date_style.alignment = 1
    elements.append(Paragraph(f"Generated: {timezone.now().strftime('%B %d, %Y %I:%M %p')}", date_style))
    elements.append(Spacer(1, 0.3*inch))
    
    # Statistics
    elements.append(Paragraph("Summary Statistics", styles['Heading2']))
    elements.append(Spacer(1, 0.1*inch))
    
    stats_data = [
        ['Metric', 'Count'],
        ['Total Complaints', complaints.count()],
        ['Pending', complaints.filter(status='pending').count()],
        ['In Progress', complaints.filter(status='in_progress').count()],
        ['Resolved', complaints.filter(status='resolved').count()],
        ['Rejected', complaints.filter(status='rejected').count()],
        ['Flagged as Spam', complaints.filter(is_spam=True).count()],
    ]
    
    stats_table = Table(stats_data, colWidths=[2*inch, 1*inch])
    stats_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4E73DF')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    elements.append(stats_table)
    elements.append(Spacer(1, 0.3*inch))
    
    # Complaints Table
    elements.append(Paragraph("Complaint Details", styles['Heading2']))
    elements.append(Spacer(1, 0.1*inch))
    
    table_data = [['Tracking', 'Complainant', 'Category', 'Status', 'Is Spam', 'Date']]
    
    for complaint in complaints[:20]:
        table_data.append([
            complaint.tracking_code,
            complaint.submitted_by.get_full_name() or complaint.submitted_by.username if complaint.submitted_by else 'Anonymous',
            complaint.category.name if complaint.category else 'Uncategorized',
            complaint.get_status_display(),
            'Yes' if complaint.is_spam else 'No',
            complaint.created_at.strftime('%Y-%m-%d')
        ])
    
    complaint_table = Table(table_data, colWidths=[1*inch, 1.5*inch, 1.2*inch, 1*inch, 0.8*inch, 1.2*inch])
    complaint_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#4E73DF')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 8),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    elements.append(complaint_table)
    
    doc.build(elements)
    return response