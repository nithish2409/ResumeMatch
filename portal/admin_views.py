import csv

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import admin_required
from .forms import AdminJobForm, EmployerProfileForm, SkillForm
from .models import EmployerProfile, Job, JobApplication, JobSkill, Recommendation, Resume, ResumeSkill, Skill

User = get_user_model()


def _attach_bar_percentages(items, count_attr):
    """Attach a 0-100 width percentage for simple CSS bar charts."""
    item_list = list(items)
    max_val = max((getattr(item, count_attr) if not isinstance(item, dict) else item[count_attr] for item in item_list), default=0)
    for item in item_list:
        val = getattr(item, count_attr) if not isinstance(item, dict) else item[count_attr]
        pct = round((val / max_val) * 100) if max_val > 0 else 0
        if isinstance(item, dict):
            item['pct'] = pct
        else:
            item.pct = pct
    return item_list


def _get_analytics_context():
    """Compute aggregate ORM statistics for Admin Dashboard, Analytics, and CSV Export."""
    total_users = User.objects.count()
    normal_users = User.objects.filter(is_staff=False, employer_profile__isnull=True).count()
    total_employers = EmployerProfile.objects.count()
    approved_employers = EmployerProfile.objects.filter(approval_status='APPROVED').count()
    pending_employers = EmployerProfile.objects.filter(approval_status='PENDING').count()

    total_jobs = Job.objects.count()
    active_jobs = Job.objects.filter(is_active=True).count()
    inactive_jobs = total_jobs - active_jobs
    total_skills = Skill.objects.count()
    total_resumes = Resume.objects.count()
    completed_resumes = Resume.objects.filter(analysis_status='COMPLETED').count()
    total_recommendations = Recommendation.objects.count()
    avg_match_score = Recommendation.objects.aggregate(avg=Avg('match_score'))['avg']

    total_applications = JobApplication.objects.count()
    avg_app_match_score = JobApplication.objects.aggregate(avg=Avg('match_score_snapshot'))['avg']
    shortlisted_or_further = JobApplication.objects.filter(
        status__in=[
            JobApplication.STATUS_SHORTLISTED,
            JobApplication.STATUS_INTERVIEW_SCHEDULED,
            JobApplication.STATUS_SELECTED,
        ]
    ).count()
    selected_apps = JobApplication.objects.filter(status=JobApplication.STATUS_SELECTED).count()
    shortlist_rate = round((shortlisted_or_further / total_applications) * 100.0, 1) if total_applications else 0.0
    selection_rate = round((selected_apps / total_applications) * 100.0, 1) if total_applications else 0.0

    apps_by_status = JobApplication.objects.values('status').annotate(count=Count('id')).order_by('-count')
    apps_by_job = (
        Job.objects.annotate(app_count=Count('applications'))
        .filter(app_count__gt=0)
        .order_by('-app_count', 'title')[:10]
    )
    apps_by_employer = (
        EmployerProfile.objects.annotate(app_count=Count('applications'))
        .filter(app_count__gt=0)
        .order_by('-app_count', 'company_name')[:10]
    )

    jobs_by_category = _attach_bar_percentages(
        Job.objects.values('category').annotate(count=Count('id')).order_by('-count', 'category'),
        'count',
    )
    top_skills = _attach_bar_percentages(
        Skill.objects.annotate(usage=Count('skill_resumes', distinct=True))
        .filter(usage__gt=0)
        .order_by('-usage', 'name')[:10],
        'usage',
    )
    top_recommended_jobs = _attach_bar_percentages(
        Job.objects.annotate(
            rec_count=Count('recommendations'),
            avg_score=Avg('recommendations__match_score'),
        )
        .filter(rec_count__gt=0)
        .order_by('-rec_count', 'title')[:10],
        'rec_count',
    )

    return {
        'total_users': total_users,
        'normal_users': normal_users,
        'total_employers': total_employers,
        'approved_employers': approved_employers,
        'pending_employers': pending_employers,
        'total_jobs': total_jobs,
        'active_jobs': active_jobs,
        'inactive_jobs': inactive_jobs,
        'total_skills': total_skills,
        'total_resumes': total_resumes,
        'completed_resumes': completed_resumes,
        'total_recommendations': total_recommendations,
        'avg_match_score': avg_match_score,
        'total_applications': total_applications,
        'avg_app_match_score': avg_app_match_score,
        'shortlist_rate': shortlist_rate,
        'selection_rate': selection_rate,
        'apps_by_status': apps_by_status,
        'apps_by_job': apps_by_job,
        'apps_by_employer': apps_by_employer,
        'jobs_by_category': jobs_by_category,
        'top_skills': top_skills,
        'top_recommended_jobs': top_recommended_jobs,
    }


@admin_required
def admin_dashboard(request):
    """Custom Administrator Dashboard with real SQLite ORM statistics."""
    context = _get_analytics_context()
    context['active_page'] = 'admin_dashboard'
    return render(request, 'portal/admin_dashboard.html', context)


@admin_required
def admin_jobs(request):
    """List, search, filter, and paginate all jobs for administrators."""
    queryset = Job.objects.annotate(
        skill_count=Count('skills', distinct=True),
        rec_count=Count('recommendations', distinct=True),
    ).order_by('id')

    q = request.GET.get('q', '').strip()
    category = request.GET.get('category', 'all').strip()
    status = request.GET.get('status', 'all').strip()

    if q:
        queryset = queryset.filter(title__icontains=q)
    if category and category != 'all':
        queryset = queryset.filter(category=category)
    if status == 'active':
        queryset = queryset.filter(is_active=True)
    elif status == 'inactive':
        queryset = queryset.filter(is_active=False)

    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'portal/admin_jobs.html', {
        'active_page': 'admin_jobs',
        'page_obj': page_obj,
        'jobs': page_obj.object_list,
        'categories': [c[0] for c in Job.CATEGORY_CHOICES],
        'current_q': q,
        'current_category': category,
        'current_status': status,
    })


def _sync_job_skills(job, selected_skills):
    """Replace JobSkill links for a job inside a transaction."""
    JobSkill.objects.filter(job=job).delete()
    for skill in selected_skills:
        JobSkill.objects.create(job=job, skill=skill)


@admin_required
def admin_job_create(request):
    """Create a new job profile and its required technical skills."""
    if request.method == 'POST':
        form = AdminJobForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                job = form.save()
                _sync_job_skills(job, form.cleaned_data['skills'])
            messages.success(request, f'Job profile "{job.title}" created successfully.')
            return redirect('portal:admin_jobs')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = AdminJobForm()

    return render(request, 'portal/admin_job_form.html', {
        'active_page': 'admin_jobs',
        'form': form,
        'is_edit': False,
    })


@admin_required
def admin_job_edit(request, pk):
    """Update an existing job profile and its required technical skills."""
    job = get_object_or_404(Job, pk=pk)
    if request.method == 'POST':
        form = AdminJobForm(request.POST, instance=job)
        if form.is_valid():
            with transaction.atomic():
                job = form.save()
                _sync_job_skills(job, form.cleaned_data['skills'])
            messages.success(request, f'Job profile "{job.title}" updated successfully.')
            return redirect('portal:admin_jobs')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = AdminJobForm(instance=job)

    return render(request, 'portal/admin_job_form.html', {
        'active_page': 'admin_jobs',
        'form': form,
        'job': job,
        'is_edit': True,
    })


@admin_required
@require_POST
def admin_job_toggle(request, pk):
    """Activate or deactivate a job profile."""
    job = get_object_or_404(Job, pk=pk)
    job.is_active = not job.is_active
    job.save(update_fields=['is_active', 'updated_at'])
    state_label = 'activated' if job.is_active else 'deactivated'
    messages.success(request, f'Job profile "{job.title}" has been {state_label}.')
    return redirect('portal:admin_jobs')


@admin_required
@require_POST
def admin_job_delete(request, pk):
    """Delete an unreferenced job; block deletion if referenced by historical recommendations or applications."""
    job = get_object_or_404(Job, pk=pk)
    if Recommendation.objects.filter(job=job).exists() or JobApplication.objects.filter(job=job).exists():
        messages.warning(
            request,
            f'Cannot delete "{job.title}" because it is referenced by historical recommendations or applications. '
            'Deactivate the job instead.',
        )
        return redirect('portal:admin_jobs')

    title = job.title
    job.delete()
    messages.success(request, f'Job profile "{title}" deleted successfully.')
    return redirect('portal:admin_jobs')


@admin_required
def admin_skills(request):
    """List, search, and paginate technical skills with job and resume counts."""
    queryset = Skill.objects.annotate(
        job_count=Count('skill_jobs', distinct=True),
        resume_count=Count('skill_resumes', distinct=True),
    ).order_by('name')

    q = request.GET.get('q', '').strip()
    if q:
        queryset = queryset.filter(name__icontains=q)

    paginator = Paginator(queryset, 15)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'portal/admin_skills.html', {
        'active_page': 'admin_skills',
        'page_obj': page_obj,
        'skills': page_obj.object_list,
        'current_q': q,
        'form': SkillForm(),
    })


@admin_required
def admin_skill_create(request):
    """Create a new technical skill."""
    if request.method == 'POST':
        form = SkillForm(request.POST)
        if form.is_valid():
            skill = form.save()
            messages.success(request, f'Technical skill "{skill.name}" added.')
            return redirect('portal:admin_skills')
        messages.error(request, 'Could not add skill. Check the validation errors below.')
    else:
        form = SkillForm()

    return render(request, 'portal/admin_skill_form.html', {
        'active_page': 'admin_skills',
        'form': form,
        'is_edit': False,
    })


@admin_required
def admin_skill_edit(request, pk):
    """Edit an existing technical skill."""
    skill = get_object_or_404(Skill, pk=pk)
    if request.method == 'POST':
        form = SkillForm(request.POST, instance=skill)
        if form.is_valid():
            skill = form.save()
            messages.success(request, f'Technical skill "{skill.name}" updated.')
            return redirect('portal:admin_skills')
        messages.error(request, 'Could not update skill. Check the validation errors below.')
    else:
        form = SkillForm(instance=skill)

    return render(request, 'portal/admin_skill_form.html', {
        'active_page': 'admin_skills',
        'form': form,
        'skill': skill,
        'is_edit': True,
    })


@admin_required
@require_POST
def admin_skill_delete(request, pk):
    """Delete an unused skill; protect skills referenced by jobs or resume analyses."""
    skill = get_object_or_404(Skill, pk=pk)
    if JobSkill.objects.filter(skill=skill).exists() or ResumeSkill.objects.filter(skill=skill).exists():
        messages.warning(
            request,
            f'Cannot delete skill "{skill.name}" because it is referenced by job requirements or resume analyses.',
        )
        return redirect('portal:admin_skills')

    name = skill.name
    skill.delete()
    messages.success(request, f'Technical skill "{name}" deleted.')
    return redirect('portal:admin_skills')


@admin_required
def admin_users(request):
    """List and search registered Job Seeker users without exposing sensitive data."""
    queryset = (
        User.objects.filter(is_staff=False, employer_profile__isnull=True)
        .annotate(resume_count=Count('resumes', distinct=True))
        .order_by('-date_joined', 'id')
    )

    q = request.GET.get('q', '').strip()
    if q:
        queryset = queryset.filter(Q(username__icontains=q) | Q(email__icontains=q))

    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'portal/admin_users.html', {
        'active_page': 'admin_users',
        'page_obj': page_obj,
        'users': page_obj.object_list,
        'current_q': q,
    })


@admin_required
@require_POST
def admin_user_toggle(request, pk):
    """Activate or deactivate a normal user account (never self or staff)."""
    target_user = get_object_or_404(User, pk=pk)
    if target_user.pk == request.user.pk or target_user.is_staff:
        return HttpResponseForbidden('Cannot modify administrator or own account.')

    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=['is_active'])
    state_label = 'reactivated' if target_user.is_active else 'deactivated'
    messages.success(request, f'User account "{target_user.username}" has been {state_label}.')
    return redirect('portal:admin_users')


@admin_required
@require_POST
def admin_user_delete(request, pk):
    """Delete a normal user account and safely remove any stored resume files."""
    target_user = get_object_or_404(User, pk=pk)
    if target_user.pk == request.user.pk or target_user.is_staff:
        return HttpResponseForbidden('Cannot delete administrator or own account.')

    username = target_user.username
    with transaction.atomic():
        for resume in target_user.resumes.all():
            if resume.file and resume.file.storage.exists(resume.file.name):
                resume.file.delete(save=False)
        target_user.delete()

    messages.success(request, f'User account "{username}" and associated records deleted.')
    return redirect('portal:admin_users')


@admin_required
def admin_analytics(request):
    """Display aggregate administrator analytics and charts."""
    context = _get_analytics_context()
    context['active_page'] = 'admin_analytics'
    return render(request, 'portal/admin_analytics.html', context)


@admin_required
def admin_export(request):
    """Render the CSV Export hub page."""
    return render(request, 'portal/admin_export.html', {'active_page': 'admin_export'})


@admin_required
def admin_export_csv(request):
    """Export jobs, skills, or aggregate analytics as CSV (no private resume text or credentials)."""
    export_type = request.GET.get('type', 'jobs').strip().lower()

    if export_type == 'jobs':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="resumematch_jobs.csv"'
        writer = csv.writer(response)
        writer.writerow(['ID', 'Title', 'Category', 'Experience Level', 'Active', 'Required Skills Count', 'Required Skills', 'Created At'])
        for job in Job.objects.prefetch_related('skills').order_by('id'):
            skills = [s.name for s in job.skills.all()]
            writer.writerow([
                job.id,
                job.title,
                job.category,
                job.experience_level,
                'Yes' if job.is_active else 'No',
                len(skills),
                '; '.join(skills),
                job.created_at.strftime('%Y-%m-%d %H:%M:%S'),
            ])
        return response

    if export_type == 'skills':
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="resumematch_skills.csv"'
        writer = csv.writer(response)
        writer.writerow(['ID', 'Skill Name', 'Associated Jobs Count', 'Extracted Resume Count'])
        skills_qs = Skill.objects.annotate(
            job_count=Count('skill_jobs', distinct=True),
            resume_count=Count('skill_resumes', distinct=True),
        ).order_by('name')
        for skill in skills_qs:
            writer.writerow([skill.id, skill.name, skill.job_count, skill.resume_count])
        return response

    if export_type == 'analytics':
        ctx = _get_analytics_context()
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="resumematch_analytics.csv"'
        writer = csv.writer(response)
        writer.writerow(['Section', 'Metric', 'Value'])
        writer.writerow(['Summary', 'Total Registered Users', ctx['total_users']])
        writer.writerow(['Summary', 'Normal Users', ctx['normal_users']])
        writer.writerow(['Summary', 'Total Jobs', ctx['total_jobs']])
        writer.writerow(['Summary', 'Active Jobs', ctx['active_jobs']])
        writer.writerow(['Summary', 'Inactive Jobs', ctx['inactive_jobs']])
        writer.writerow(['Summary', 'Total Technical Skills', ctx['total_skills']])
        writer.writerow(['Summary', 'Total Resumes Uploaded', ctx['total_resumes']])
        writer.writerow(['Summary', 'Completed Resume Analyses', ctx['completed_resumes']])
        writer.writerow(['Summary', 'Total Recommendations Generated', ctx['total_recommendations']])
        avg_val = f"{ctx['avg_match_score']:.2f}%" if ctx['avg_match_score'] is not None else '0.00%'
        writer.writerow(['Summary', 'Average Match Score', avg_val])
        for row in ctx['jobs_by_category']:
            writer.writerow(['Jobs By Category', row['category'], row['count']])
        for skill in ctx['top_skills']:
            writer.writerow(['Top Extracted Skills', skill.name, skill.usage])
        for job in ctx['top_recommended_jobs']:
            writer.writerow(['Top Recommended Jobs', job.title, job.rec_count])
        return response

    if export_type == 'recruitment':
        ctx = _get_analytics_context()
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="resumematch_recruitment.csv"'
        writer = csv.writer(response)
        writer.writerow(['Section', 'Metric', 'Value'])
        writer.writerow(['Employers', 'Total Employers', ctx['total_employers']])
        writer.writerow(['Employers', 'Approved Employers', ctx['approved_employers']])
        writer.writerow(['Employers', 'Pending Employers', ctx['pending_employers']])
        writer.writerow(['Applications', 'Total Applications', ctx['total_applications']])
        avg_app = f"{ctx['avg_app_match_score']:.2f}%" if ctx['avg_app_match_score'] is not None else '0.00%'
        writer.writerow(['Applications', 'Average Application Match Score', avg_app])
        writer.writerow(['Applications', 'Shortlist Rate', f"{ctx['shortlist_rate']}%"])
        writer.writerow(['Applications', 'Selection Rate', f"{ctx['selection_rate']}%"])
        for row in ctx['apps_by_status']:
            writer.writerow(['Applications By Status', row['status'], row['count']])
        for job in ctx['apps_by_job']:
            writer.writerow(['Applications By Job', job.title, job.app_count])
        for emp in ctx['apps_by_employer']:
            writer.writerow(['Applications By Employer', emp.company_name, emp.app_count])
        return response

    return HttpResponse('Invalid export type.', status=400)


@admin_required
def admin_employers(request):
    """List, search, and filter employer accounts for administrator approval & management."""
    queryset = EmployerProfile.objects.select_related('user').annotate(
        job_count=Count('jobs', distinct=True),
        app_count=Count('applications', distinct=True),
    ).order_by('company_name', 'id')

    q = request.GET.get('q', '').strip()
    status = request.GET.get('status', 'all').strip()
    if q:
        queryset = queryset.filter(
            Q(company_name__icontains=q)
            | Q(company_email__icontains=q)
            | Q(user__username__icontains=q)
        )
    if status in {'PENDING', 'APPROVED', 'REJECTED'}:
        queryset = queryset.filter(approval_status=status)

    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'portal/admin_employers.html', {
        'active_page': 'admin_employers',
        'page_obj': page_obj,
        'employers': page_obj.object_list,
        'current_q': q,
        'current_status': status,
    })


@admin_required
@require_POST
def admin_employer_approve(request, pk):
    """Approve a pending or rejected employer account."""
    profile = get_object_or_404(EmployerProfile, pk=pk)
    profile.approval_status = 'APPROVED'
    profile.save(update_fields=['approval_status'])
    messages.success(request, f'Employer "{profile.company_name}" approved.')
    return redirect('portal:admin_employers')


@admin_required
@require_POST
def admin_employer_reject(request, pk):
    """Reject an employer account."""
    profile = get_object_or_404(EmployerProfile, pk=pk)
    profile.approval_status = 'REJECTED'
    profile.save(update_fields=['approval_status'])
    messages.info(request, f'Employer "{profile.company_name}" rejected.')
    return redirect('portal:admin_employers')


@admin_required
@require_POST
def admin_employer_toggle(request, pk):
    """Deactivate or reactivate an employer's user account."""
    profile = get_object_or_404(EmployerProfile, pk=pk)
    profile.user.is_active = not profile.user.is_active
    profile.user.save(update_fields=['is_active'])
    state = 'reactivated' if profile.user.is_active else 'deactivated'
    messages.success(request, f'Employer "{profile.company_name}" has been {state}.')
    return redirect('portal:admin_employers')


@admin_required
def admin_employer_edit(request, pk):
    """Allow administrators to update company information for an employer."""
    profile = get_object_or_404(EmployerProfile, pk=pk)
    if request.method == 'POST':
        form = EmployerProfileForm(request.POST, instance=profile)
        if form.is_valid():
            form.save()
            messages.success(request, f'Company information for "{profile.company_name}" updated.')
            return redirect('portal:admin_employers')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = EmployerProfileForm(instance=profile)

    return render(request, 'portal/admin_employer_form.html', {
        'active_page': 'admin_employers',
        'employer': profile,
        'form': form,
    })


@admin_required
def admin_applications(request):
    """Monitor application metadata without exposing private candidate documents."""
    queryset = JobApplication.objects.select_related('job', 'employer').order_by('-created_at')
    status = request.GET.get('status', 'all').strip()
    if status and status != 'all':
        queryset = queryset.filter(status=status)

    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))
    return render(request, 'portal/admin_applications.html', {
        'active_page': 'admin_applications',
        'page_obj': page_obj,
        'applications': page_obj.object_list,
        'status_choices': [s[0] for s in JobApplication.STATUS_CHOICES],
        'current_status': status,
    })
