from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.files.base import ContentFile
from django.core.paginator import Paginator
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .application_pdf import generate_application_pdf_bytes
from .decorators import job_seeker_required
from .forms import JobApplicationForm
from .models import ApplicationStatusHistory, Job, JobApplication, Resume


def _compute_job_match_snapshot(resume, job):
    """Compute extracted, matched, missing skills and match score on the backend."""
    extracted = sorted(resume.skills.values_list('name', flat=True))
    required = sorted(job.skills.values_list('name', flat=True))
    extracted_set = set(extracted)
    required_set = set(required)
    matched = sorted(extracted_set & required_set)
    missing = sorted(required_set - extracted_set)
    score = round((len(matched) / len(required_set)) * 100.0, 2) if required_set else 0.0
    return extracted, matched, missing, score


def _resolve_candidate_resume(user, resume_id=None, session=None):
    """Resolve a COMPLETED resume strictly owned by `user`."""
    qs = Resume.objects.filter(user=user, analysis_status='COMPLETED').prefetch_related('skills')
    if resume_id:
        return get_object_or_404(qs, pk=resume_id)
    if session and session.get('last_analyzed_resume_id'):
        found = qs.filter(pk=session['last_analyzed_resume_id']).first()
        if found:
            return found
    return qs.first()


@job_seeker_required
def apply_for_job(request, job_pk):
    """Prefilled job application workflow with backend validation, snapshot, and ReportLab PDF."""
    job = get_object_or_404(Job.objects.select_related('employer__user').prefetch_related('skills'), pk=job_pk)

    existing_app = JobApplication.objects.filter(applicant=request.user, job=job).first()
    if existing_app:
        messages.info(request, f'You have already applied for "{job.title}".')
        return redirect('portal:application_detail', pk=existing_app.pk)

    if not job.is_accepting_applications():
        messages.error(request, f'"{job.title}" is not currently accepting applications.')
        return redirect('portal:job_detail', pk=job.pk)

    requested_resume_id = request.POST.get('resume_id') or request.GET.get('resume_id')
    resume = _resolve_candidate_resume(request.user, requested_resume_id, request.session)
    if resume is None:
        messages.warning(request, 'Please upload and analyze a readable PDF resume before applying.')
        return redirect('portal:analyze')

    extracted, matched, missing, match_score = _compute_job_match_snapshot(resume, job)

    if request.method == 'POST':
        form = JobApplicationForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    app = form.save(commit=False)
                    app.applicant = request.user
                    app.job = job
                    app.employer = job.employer
                    app.resume = resume
                    app.job_title_snapshot = job.title
                    app.company_name_snapshot = job.employer.company_name
                    app.original_resume_filename = resume.original_filename
                    app.extracted_skills_snapshot = extracted
                    app.matched_skills_snapshot = matched
                    app.missing_skills_snapshot = missing
                    app.match_score_snapshot = match_score
                    app.status = JobApplication.STATUS_SUBMITTED
                    app.save()

                    # Save immutable copy of the submitted original PDF resume
                    if resume.file and resume.file.storage.exists(resume.file.name):
                        with resume.file.open('rb') as rf:
                            app.resume_copy.save(
                                f'resume_{app.pk}.pdf',
                                ContentFile(rf.read()),
                                save=False,
                            )

                    # Generate application summary PDF via ReportLab; rollback on failure
                    pdf_bytes = generate_application_pdf_bytes(app)
                    app.application_pdf.save(
                        f'application_{app.pk}.pdf',
                        ContentFile(pdf_bytes),
                        save=False,
                    )
                    app.save(update_fields=['resume_copy', 'application_pdf'])

                    ApplicationStatusHistory.objects.create(
                        application=app,
                        previous_status='',
                        new_status=JobApplication.STATUS_SUBMITTED,
                        changed_by=request.user,
                        candidate_remarks='Application submitted successfully.',
                    )
            except Exception:
                messages.error(
                    request,
                    'Unable to generate the application PDF. Your application was not submitted; please try again.',
                )
                return render(request, 'portal/apply_job.html', {
                    'active_page': 'explore_jobs',
                    'job': job,
                    'resume': resume,
                    'form': form,
                    'extracted_skills': extracted,
                    'matched_skills': matched,
                    'missing_skills': missing,
                    'match_score': match_score,
                })

            messages.success(request, f'Application APP-{app.pk} submitted for "{job.title}".')
            return redirect('portal:application_detail', pk=app.pk)
        messages.error(request, 'Please correct the errors below before submitting.')
    else:
        full_name = f'{request.user.first_name} {request.user.last_name}'.strip() or request.user.username
        form = JobApplicationForm(initial={
            'full_name': full_name,
            'email': request.user.email,
        })

    return render(request, 'portal/apply_job.html', {
        'active_page': 'explore_jobs',
        'job': job,
        'resume': resume,
        'form': form,
        'extracted_skills': extracted,
        'matched_skills': matched,
        'missing_skills': missing,
        'match_score': match_score,
    })


@job_seeker_required
def my_applications(request):
    """Paginated list of the Job Seeker's own applications with unread update indicators."""
    queryset = (
        JobApplication.objects.filter(applicant=request.user)
        .select_related('job', 'employer', 'interview')
        .order_by('-created_at')
    )
    unread_count = queryset.filter(has_unread_update=True).count()
    paginator = Paginator(queryset, 10)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'portal/my_applications.html', {
        'active_page': 'my_applications',
        'page_obj': page_obj,
        'applications': page_obj.object_list,
        'unread_count': unread_count,
    })


@job_seeker_required
def application_detail(request, pk):
    """Display candidate-facing application details, status timeline, and interview info."""
    application = get_object_or_404(
        JobApplication.objects.select_related('job', 'employer').prefetch_related('status_history'),
        pk=pk,
        applicant=request.user,
    )
    if application.has_unread_update:
        application.has_unread_update = False
        application.save(update_fields=['has_unread_update'])

    interview = getattr(application, 'interview', None)
    return render(request, 'portal/application_detail.html', {
        'active_page': 'my_applications',
        'application': application,
        'history': application.status_history.all(),
        'interview': interview,
    })


@job_seeker_required
@require_POST
def withdraw_application(request, pk):
    """Allow a job seeker to withdraw their own non-final application."""
    application = get_object_or_404(JobApplication, pk=pk, applicant=request.user)
    if not application.can_withdraw():
        messages.error(request, f'Cannot withdraw an application with status "{application.status}".')
        return redirect('portal:application_detail', pk=application.pk)

    with transaction.atomic():
        prev = application.status
        application.status = JobApplication.STATUS_WITHDRAWN
        application.save(update_fields=['status', 'updated_at'])
        ApplicationStatusHistory.objects.create(
            application=application,
            previous_status=prev,
            new_status=JobApplication.STATUS_WITHDRAWN,
            changed_by=request.user,
            candidate_remarks='Application withdrawn by candidate.',
        )

    messages.info(request, f'Application APP-{application.pk} has been withdrawn.')
    return redirect('portal:application_detail', pk=application.pk)


def _can_access_application_documents(user, application):
    """Allow access only to the applicant or the approved employer owning the job."""
    if not user.is_authenticated:
        return False
    if application.applicant_id == user.id:
        return True
    if (
        not user.is_staff
        and hasattr(user, 'employer_profile')
        and user.is_active
        and user.employer_profile.approval_status == 'APPROVED'
        and application.employer_id == user.employer_profile.id
    ):
        return True
    return False


@login_required
def download_application_pdf(request, pk):
    """Serve generated application PDF only to the applicant or assigned approved employer."""
    application = get_object_or_404(JobApplication, pk=pk)
    if not _can_access_application_documents(request.user, application):
        return HttpResponseForbidden('You are not authorized to access this application document.')
    if not application.application_pdf or not application.application_pdf.storage.exists(application.application_pdf.name):
        raise Http404('Application PDF not found.')

    return FileResponse(
        application.application_pdf.open('rb'),
        as_attachment=True,
        filename=f'Application_APP-{application.pk}.pdf',
    )


@login_required
def download_application_resume(request, pk):
    """Serve immutable submitted resume copy only to the applicant or assigned approved employer."""
    application = get_object_or_404(JobApplication, pk=pk)
    if not _can_access_application_documents(request.user, application):
        return HttpResponseForbidden('You are not authorized to access this resume.')

    file_field = application.resume_copy
    if (not file_field or not file_field.storage.exists(file_field.name)) and application.resume:
        file_field = application.resume.file

    if not file_field or not file_field.storage.exists(file_field.name):
        raise Http404('Submitted resume file not found.')

    return FileResponse(
        file_field.open('rb'),
        as_attachment=True,
        filename=application.original_resume_filename,
    )
