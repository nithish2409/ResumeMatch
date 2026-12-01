import csv

from django.contrib import messages
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .decorators import employer_required
from .forms import ApplicationStatusUpdateForm, EmployerProfileForm, InterviewScheduleForm, ProfileImageForm
from .models import ApplicationStatusHistory, Interview, Job, JobApplication, UserProfile


@employer_required
def employer_dashboard(request):
    """Employer dashboard displaying live recruitment statistics for their assigned jobs."""
    employer = request.user.employer_profile
    apps = JobApplication.objects.filter(employer=employer)

    context = {
        'active_page': 'employer_dashboard',
        'employer': employer,
        'total_assigned_jobs': Job.objects.filter(employer=employer).count(),
        'total_applications': apps.count(),
        'awaiting_review': apps.filter(status=JobApplication.STATUS_SUBMITTED).count(),
        'under_review': apps.filter(status=JobApplication.STATUS_UNDER_REVIEW).count(),
        'shortlisted': apps.filter(status=JobApplication.STATUS_SHORTLISTED).count(),
        'interviews_scheduled': apps.filter(status=JobApplication.STATUS_INTERVIEW_SCHEDULED).count(),
        'selected_count': apps.filter(status=JobApplication.STATUS_SELECTED).count(),
        'rejected_count': apps.filter(status=JobApplication.STATUS_REJECTED).count(),
        'recent_applications': apps.select_related('job').order_by('-created_at')[:5],
    }
    return render(request, 'portal/employer_dashboard.html', context)


@employer_required
def employer_jobs(request):
    """List jobs assigned to the logged-in employer (read-only)."""
    employer = request.user.employer_profile
    queryset = (
        Job.objects.filter(employer=employer)
        .prefetch_related('skills')
        .annotate(app_count=Count('applications', distinct=True))
        .order_by('id')
    )
    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'portal/employer_jobs.html', {
        'active_page': 'employer_jobs',
        'page_obj': page_obj,
        'jobs': page_obj.object_list,
    })


def _filter_employer_applications(request, employer):
    """Shared filtering and sorting for employer applications list."""
    queryset = (
        JobApplication.objects.filter(employer=employer)
        .select_related('job', 'interview')
    )

    q = request.GET.get('q', '').strip()
    skill = request.GET.get('skill', '').strip()
    job_id = request.GET.get('job', '').strip()
    status = request.GET.get('status', 'all').strip()
    sort_by = request.GET.get('sort', 'date_desc').strip()

    if q:
        queryset = queryset.filter(Q(full_name__icontains=q) | Q(email__icontains=q))
    if job_id and job_id != 'all' and job_id.isdigit():
        queryset = queryset.filter(job_id=int(job_id))
    if status and status != 'all':
        queryset = queryset.filter(status=status)

    sort_map = {
        'score_desc': ('-match_score_snapshot', '-created_at'),
        'score_asc': ('match_score_snapshot', '-created_at'),
        'date_asc': ('created_at',),
        'date_desc': ('-created_at',),
    }
    queryset = queryset.order_by(*sort_map.get(sort_by, ('-created_at',)))

    if skill:
        skill_lower = skill.lower()
        filtered = [
            app for app in queryset
            if any(skill_lower in s.lower() for s in (app.extracted_skills_snapshot or []))
        ]
        return filtered

    return queryset


@employer_required
def employer_applications(request):
    """List, search, filter, sort, and paginate applications for the employer's jobs."""
    employer = request.user.employer_profile
    filtered = _filter_employer_applications(request, employer)
    paginator = Paginator(filtered, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'portal/employer_applications.html', {
        'active_page': 'employer_applications',
        'page_obj': page_obj,
        'applications': page_obj.object_list,
        'assigned_jobs': Job.objects.filter(employer=employer).order_by('title'),
        'status_choices': [s[0] for s in JobApplication.STATUS_CHOICES],
        'current_q': request.GET.get('q', '').strip(),
        'current_skill': request.GET.get('skill', '').strip(),
        'current_job': request.GET.get('job', 'all').strip(),
        'current_status': request.GET.get('status', 'all').strip(),
        'current_sort': request.GET.get('sort', 'date_desc').strip(),
    })


@employer_required
def employer_shortlisted(request):
    """List shortlisted candidates for the employer."""
    employer = request.user.employer_profile
    queryset = (
        JobApplication.objects.filter(employer=employer, status=JobApplication.STATUS_SHORTLISTED)
        .select_related('job')
        .order_by('-match_score_snapshot', '-created_at')
    )
    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))
    return render(request, 'portal/employer_shortlisted.html', {
        'active_page': 'employer_shortlisted',
        'page_obj': page_obj,
        'applications': page_obj.object_list,
    })


@employer_required
def employer_interviews(request):
    """List scheduled interviews for the employer's applications."""
    employer = request.user.employer_profile
    queryset = (
        Interview.objects.filter(application__employer=employer)
        .select_related('application', 'application__job')
        .order_by('scheduled_at')
    )
    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))
    return render(request, 'portal/employer_interviews.html', {
        'active_page': 'employer_interviews',
        'page_obj': page_obj,
        'interviews': page_obj.object_list,
    })


@employer_required
def employer_application_detail(request, pk):
    """Detailed candidate view with status transition and interview scheduling controls."""
    employer = request.user.employer_profile
    application = get_object_or_404(
        JobApplication.objects.select_related('job').prefetch_related('status_history'),
        pk=pk,
        employer=employer,
    )
    allowed_next = application.allowed_next_statuses()
    interview = getattr(application, 'interview', None)

    status_form = ApplicationStatusUpdateForm()
    status_form.fields['new_status'].choices = [(s, s) for s in allowed_next]
    interview_form = InterviewScheduleForm(instance=interview)

    return render(request, 'portal/employer_application_detail.html', {
        'active_page': 'employer_applications',
        'application': application,
        'history': application.status_history.all(),
        'allowed_next': allowed_next,
        'interview': interview,
        'status_form': status_form,
        'interview_form': interview_form,
    })


@employer_required
@require_POST
def employer_update_status(request, pk):
    """Validate and apply an atomic application status transition."""
    employer = request.user.employer_profile
    with transaction.atomic():
        application = get_object_or_404(
            JobApplication.objects.select_for_update(),
            pk=pk,
            employer=employer,
        )
        allowed_next = application.allowed_next_statuses()
        new_status = request.POST.get('new_status', '').strip()
        candidate_remarks = request.POST.get('candidate_remarks', '').strip()
        private_notes = request.POST.get('private_notes', '').strip()

        if new_status == JobApplication.STATUS_INTERVIEW_SCHEDULED:
            messages.error(request, 'Use the Schedule Interview form to move an application to Interview Scheduled.')
            return redirect('portal:employer_application_detail', pk=application.pk)

        if new_status not in allowed_next:
            messages.error(request, f'Invalid status transition from "{application.status}" to "{new_status}".')
            return redirect('portal:employer_application_detail', pk=application.pk)

        prev_status = application.status
        application.status = new_status
        application.has_unread_update = True
        application.save(update_fields=['status', 'has_unread_update', 'updated_at'])

        ApplicationStatusHistory.objects.create(
            application=application,
            previous_status=prev_status,
            new_status=new_status,
            changed_by=request.user,
            candidate_remarks=candidate_remarks,
            private_notes=private_notes,
        )

    messages.success(request, f'Application APP-{application.pk} status updated to "{new_status}".')
    return redirect('portal:employer_application_detail', pk=application.pk)


@employer_required
@require_POST
def employer_schedule_interview(request, pk):
    """Schedule or reschedule an interview atomically with future-time validation."""
    employer = request.user.employer_profile
    application = get_object_or_404(JobApplication, pk=pk, employer=employer)
    existing_interview = getattr(application, 'interview', None)

    if application.status in JobApplication.FINAL_STATUSES:
        messages.error(request, 'Cannot schedule or reschedule an interview for a finalized application.')
        return redirect('portal:employer_application_detail', pk=application.pk)

    if (
        existing_interview is None
        and JobApplication.STATUS_INTERVIEW_SCHEDULED not in application.allowed_next_statuses()
    ):
        messages.error(request, 'Application must be Shortlisted before scheduling an interview.')
        return redirect('portal:employer_application_detail', pk=application.pk)

    form = InterviewScheduleForm(request.POST, instance=existing_interview)
    if form.is_valid():
        with transaction.atomic():
            app_locked = JobApplication.objects.select_for_update().get(pk=application.pk)
            interview = form.save(commit=False)
            interview.application = app_locked
            is_reschedule = existing_interview is not None
            if is_reschedule:
                interview.reschedule_count = existing_interview.reschedule_count + 1
            interview.save()

            prev_status = app_locked.status
            app_locked.status = JobApplication.STATUS_INTERVIEW_SCHEDULED
            app_locked.has_unread_update = True
            app_locked.save(update_fields=['status', 'has_unread_update', 'updated_at'])

            remark = (
                f'Interview rescheduled ({interview.mode}) for {interview.scheduled_at.strftime("%Y-%m-%d %H:%M")}.'
                if is_reschedule
                else f'Interview scheduled ({interview.mode}) for {interview.scheduled_at.strftime("%Y-%m-%d %H:%M")}.'
            )
            ApplicationStatusHistory.objects.create(
                application=app_locked,
                previous_status=prev_status,
                new_status=JobApplication.STATUS_INTERVIEW_SCHEDULED,
                changed_by=request.user,
                candidate_remarks=remark,
            )

        messages.success(request, 'Interview details saved and candidate notified.')
        return redirect('portal:employer_application_detail', pk=application.pk)

    messages.error(request, 'Could not schedule interview. Please check the form errors.')
    allowed_next = application.allowed_next_statuses()
    status_form = ApplicationStatusUpdateForm()
    status_form.fields['new_status'].choices = [(s, s) for s in allowed_next]
    return render(request, 'portal/employer_application_detail.html', {
        'active_page': 'employer_applications',
        'application': application,
        'history': application.status_history.all(),
        'allowed_next': allowed_next,
        'interview': existing_interview,
        'status_form': status_form,
        'interview_form': form,
    })


@employer_required
def employer_reports(request):
    """Display recruitment analytics for the employer's own assigned jobs."""
    employer = request.user.employer_profile
    apps = JobApplication.objects.filter(employer=employer)
    by_job = (
        Job.objects.filter(employer=employer)
        .annotate(app_count=Count('applications'), avg_score=Avg('applications__match_score_snapshot'))
        .order_by('-app_count', 'title')
    )
    by_status = apps.values('status').annotate(count=Count('id')).order_by('-count')

    return render(request, 'portal/employer_reports.html', {
        'active_page': 'employer_reports',
        'employer': employer,
        'by_job': by_job,
        'by_status': by_status,
        'total_apps': apps.count(),
        'avg_score': apps.aggregate(avg=Avg('match_score_snapshot'))['avg'],
    })


@employer_required
def employer_reports_csv(request):
    """Export aggregate recruitment summary CSV for the logged-in employer."""
    employer = request.user.employer_profile
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="employer_recruitment_report.csv"'
    writer = csv.writer(response)
    writer.writerow(['Job Title', 'Applications', 'Average Match Score'])
    jobs_qs = (
        Job.objects.filter(employer=employer)
        .annotate(app_count=Count('applications'), avg_score=Avg('applications__match_score_snapshot'))
        .order_by('title')
    )
    for j in jobs_qs:
        avg_str = f'{j.avg_score:.2f}%' if j.avg_score is not None else '0.00%'
        writer.writerow([j.title, j.app_count, avg_str])
    return response


@employer_required
def employer_company_profile(request):
    """Allow an approved employer to view and update their company profile and avatar."""
    employer = request.user.employer_profile
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = EmployerProfileForm(request.POST, instance=employer)
        if form.is_valid():
            form.save()
            messages.success(request, 'Company profile updated successfully.')
            return redirect('portal:employer_company_profile')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = EmployerProfileForm(instance=employer)

    return render(request, 'portal/employer_company_profile.html', {
        'active_page': 'employer_company_profile',
        'employer': employer,
        'form': form,
        'image_form': ProfileImageForm(),
        'user_profile': user_profile,
    })
