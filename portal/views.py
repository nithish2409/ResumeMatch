from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.models import Group
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Max, Q
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST
from django.views.generic import DetailView, ListView

from .decorators import get_role_dashboard_url, is_employer_user, job_seeker_required
from .forms import EmployerSignUpForm, ProfileImageForm, ResumeUploadForm, SignUpForm, UserProfileForm
from .job_matcher import generate_recommendations_for_resume, get_recommendation_level
from .models import EmployerProfile, Job, JobApplication, Recommendation, Resume, ResumeSkill, Skill, UserProfile
from .resume_parser import extract_skills_from_text, extract_text_from_pdf

THEME_CHOICES = ('light', 'dark')


def _init_analysis_session_keys(session):
    """Ensure analysis-related session keys exist without overwriting values."""
    session.setdefault('last_analyzed_resume_id', None)
    session.setdefault('session_analysis_count', 0)


def home(request):
    """Function-based view rendering the ResumeMatch homepage with live database counts."""
    context = {
        'active_page': 'home',
        'active_jobs_count': Job.objects.filter(is_active=True).count(),
        'skills_count': Skill.objects.count(),
    }
    return render(request, 'portal/home.html', context)


def _get_filtered_jobs_queryset(request):
    """Shared ORM queryset builder for ExploreJobsView and jobs_api."""
    queryset = (
        Job.objects.filter(is_active=True)
        .prefetch_related('skills')
        .annotate(skill_count=Count('skills', distinct=True))
    )

    query = request.GET.get('q', '').strip()
    category = request.GET.get('category', '').strip()
    experience = request.GET.get('experience', '').strip()
    sort_by = request.GET.get('sort', 'default').strip()

    # Update session tracking for browsing, keyword, and category
    request.session['jobs_browse_count'] = request.session.get('jobs_browse_count', 0) + 1
    if query:
        request.session['last_searched_keyword'] = query
    if category and category != 'all':
        request.session['last_selected_category'] = category

    if query:
        queryset = queryset.filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(skills__name__icontains=query)
        ).distinct()

    if category and category != 'all':
        queryset = queryset.filter(category=category)

    if experience and experience != 'all':
        queryset = queryset.filter(experience_level=experience)

    sort_mapping = {
        'title_asc': ('title', 'id'),
        'title_desc': ('-title', 'id'),
        'category_asc': ('category', 'title', 'id'),
        'skills_desc': ('-skill_count', 'id'),
        'default': ('id',),
    }
    order_fields = sort_mapping.get(sort_by, ('id',))
    return queryset.order_by(*order_fields)


class ExploreJobsView(ListView):
    """Class-based view listing active SQLite job profiles with search, filter, sort, and pagination."""

    model = Job
    template_name = 'portal/explore_jobs.html'
    context_object_name = 'jobs'
    paginate_by = 10

    def get_queryset(self):
        return _get_filtered_jobs_queryset(self.request)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_page'] = 'explore_jobs'
        context['total_active_jobs'] = Job.objects.filter(is_active=True).count()
        context['total_matching_jobs'] = context['paginator'].count
        context['total_skills'] = Skill.objects.count()
        context['categories'] = [c[0] for c in Job.CATEGORY_CHOICES]
        context['experience_levels'] = [e[0] for e in Job.EXPERIENCE_CHOICES]
        context['current_q'] = self.request.GET.get('q', '').strip()
        context['current_category'] = self.request.GET.get('category', 'all').strip()
        context['current_experience'] = self.request.GET.get('experience', 'all').strip()
        context['current_sort'] = self.request.GET.get('sort', 'default').strip()
        context['preferred_category'] = self.request.COOKIES.get('preferred_category', '')
        return context


@require_GET
def jobs_api(request):
    """JSON endpoint for Fetch API job search, filtering, sorting, and pagination."""
    valid_sorts = {'default', 'title_asc', 'title_desc', 'category_asc', 'skills_desc'}
    sort_by = request.GET.get('sort', 'default').strip()
    if sort_by not in valid_sorts:
        return JsonResponse({'error': 'Invalid sort parameter.'}, status=400)

    queryset = _get_filtered_jobs_queryset(request)
    paginator = Paginator(queryset, 10)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)

    jobs_payload = [
        {
            'id': job.id,
            'title': job.title,
            'category': job.category,
            'experience_level': job.experience_level,
            'description': job.description,
            'detail_url': reverse('portal:job_detail', kwargs={'pk': job.pk}),
            'skills': [s.name for s in job.skills.all()],
        }
        for job in page_obj.object_list
    ]

    return JsonResponse({
        'jobs': jobs_payload,
        'total_matching': paginator.count,
        'total_active_jobs': Job.objects.filter(is_active=True).count(),
        'page': page_obj.number,
        'num_pages': paginator.num_pages,
        'has_previous': page_obj.has_previous(),
        'has_next': page_obj.has_next(),
        'previous_page': page_obj.previous_page_number() if page_obj.has_previous() else None,
        'next_page': page_obj.next_page_number() if page_obj.has_next() else None,
    })


class JobDetailView(DetailView):
    """Class-based view displaying a single active job profile and its required skills."""

    model = Job
    template_name = 'portal/job_detail.html'
    context_object_name = 'job'

    def get_queryset(self):
        return Job.objects.filter(is_active=True).select_related('employer__user').prefetch_related('skills')

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['active_page'] = 'explore_jobs'
        context['is_accepting_applications'] = self.object.is_accepting_applications()
        if self.request.user.is_authenticated and not self.request.user.is_staff and not hasattr(self.request.user, 'employer_profile'):
            context['existing_application'] = JobApplication.objects.filter(
                applicant=self.request.user,
                job=self.object,
            ).first()
        return context


def signup_view(request):
    """Register a new Job Seeker account using Django's built-in UserCreationForm."""
    if request.user.is_authenticated:
        return redirect(get_role_dashboard_url(request.user))

    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            job_seeker_group, _ = Group.objects.get_or_create(name='Job Seeker')
            user.groups.add(job_seeker_group)
            login(request, user)
            _init_analysis_session_keys(request.session)
            messages.success(request, f'Welcome to ResumeMatch, {user.username}! Your account has been created.')
            return redirect('portal:dashboard')
        messages.error(request, 'Please correct the errors below to complete registration.')
    else:
        form = SignUpForm()

    return render(request, 'portal/signup.html', {'active_page': 'signup', 'form': form})


def employer_signup_view(request):
    """Register a new Employer account in PENDING approval state."""
    if request.user.is_authenticated:
        return redirect(get_role_dashboard_url(request.user))

    if request.method == 'POST':
        form = EmployerSignUpForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                user = form.save()
                employer_group, _ = Group.objects.get_or_create(name='Employer')
                user.groups.add(employer_group)
                EmployerProfile.objects.create(
                    user=user,
                    company_name=form.cleaned_data['company_name'].strip(),
                    company_email=form.cleaned_data['company_email'].strip(),
                    company_website=(form.cleaned_data.get('company_website') or '').strip(),
                    company_location=form.cleaned_data['company_location'].strip(),
                    company_description=(form.cleaned_data.get('company_description') or '').strip(),
                    approval_status='PENDING',
                )
            messages.info(
                request,
                'Employer registration submitted. Your account is pending administrator approval before you can sign in to the Employer Portal.',
            )
            return redirect('portal:login')
        messages.error(request, 'Please correct the errors below to submit employer registration.')
    else:
        form = EmployerSignUpForm()

    return render(request, 'portal/employer_signup.html', {'active_page': 'employer_signup', 'form': form})


def login_view(request):
    """Authenticate an existing user and redirect based on role (Admin, Employer, or Job Seeker)."""
    if request.user.is_authenticated:
        return redirect(get_role_dashboard_url(request.user))

    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            if hasattr(user, 'employer_profile') and not user.is_staff:
                status = user.employer_profile.approval_status
                if status == 'PENDING':
                    messages.warning(request, 'Your employer account is still pending administrator approval.')
                    return render(request, 'portal/login.html', {'active_page': 'login', 'form': form})
                if status == 'REJECTED':
                    messages.error(request, 'Your employer account registration was rejected.')
                    return render(request, 'portal/login.html', {'active_page': 'login', 'form': form})

            login(request, user)
            _init_analysis_session_keys(request.session)
            messages.success(request, f'Welcome back, {user.username}!')
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url and next_url.startswith('/'):
                return redirect(next_url)
            return redirect(get_role_dashboard_url(user))
        messages.error(request, 'Invalid username or password. Please try again.')
    else:
        form = AuthenticationForm(request)

    return render(request, 'portal/login.html', {
        'active_page': 'login',
        'form': form,
        'next': request.GET.get('next', ''),
    })


@require_POST
def logout_view(request):
    """Log out the current user via POST request with CSRF protection."""
    logout(request)
    messages.info(request, 'You have been logged out successfully.')
    return redirect('portal:home')


@login_required
def dashboard(request):
    """Protected user dashboard displaying real SQLite statistics, session state, and cookie preferences."""
    _init_analysis_session_keys(request.session)
    user_role = 'Administrator' if request.user.is_staff else 'Job Seeker'
    categories = [c[0] for c in Job.CATEGORY_CHOICES]
    current_theme = request.COOKIES.get('theme', 'light')
    if current_theme not in THEME_CHOICES:
        current_theme = 'light'
    preferred_category = request.COOKIES.get('preferred_category', '')

    user_resumes = Resume.objects.filter(user=request.user)
    stats = user_resumes.aggregate(
        total_resumes=Count('id'),
        latest_analysis_date=Max('uploaded_at'),
    )
    completed_analyses = user_resumes.filter(analysis_status='COMPLETED').count()
    highest_match_score = (
        Recommendation.objects.filter(resume__user=request.user)
        .aggregate(max_score=Max('match_score'))['max_score']
    )
    latest_recommendation = (
        Recommendation.objects.filter(resume__user=request.user)
        .select_related('job', 'resume')
        .order_by('-resume__uploaded_at', '-match_score', 'job_id')
        .first()
    )
    recent_resumes = (
        user_resumes.annotate(
            skill_count=Count('skills', distinct=True),
            top_score=Max('recommendations__match_score'),
        )
        .order_by('-uploaded_at')[:5]
    )

    last_resume_id = request.session.get('last_analyzed_resume_id')
    last_analyzed_resume = None
    if last_resume_id:
        last_analyzed_resume = user_resumes.filter(pk=last_resume_id).first()

    context = {
        'active_page': 'dashboard',
        'user_role': user_role,
        'total_resumes': stats['total_resumes'] or 0,
        'completed_analyses': completed_analyses,
        'latest_analysis_date': stats['latest_analysis_date'],
        'highest_match_score': highest_match_score,
        'latest_recommendation': latest_recommendation,
        'recent_resumes': recent_resumes,
        'last_analyzed_resume': last_analyzed_resume,
        'categories': categories,
        'current_theme': current_theme,
        'preferred_category': preferred_category,
        'session_info': {
            'last_searched_keyword': request.session.get('last_searched_keyword', 'None'),
            'last_selected_category': request.session.get('last_selected_category', 'None'),
            'jobs_browse_count': request.session.get('jobs_browse_count', 0),
            'last_analyzed_resume_id': last_resume_id,
            'session_analysis_count': request.session.get('session_analysis_count', 0),
        },
    }
    return render(request, 'portal/dashboard.html', context)


@login_required
@require_POST
def update_preferences(request):
    """Save or reset cookie-based user preferences (theme and preferred job category)."""
    action = request.POST.get('action', 'save')
    response = redirect('portal:dashboard')

    if action == 'reset':
        response.delete_cookie('theme')
        response.delete_cookie('preferred_category')
        messages.info(request, 'Preferences reset to defaults.')
        return response

    theme = request.POST.get('theme', 'light')
    if theme not in THEME_CHOICES:
        theme = 'light'

    valid_categories = [c[0] for c in Job.CATEGORY_CHOICES]
    preferred_category = request.POST.get('preferred_category', '').strip()
    if preferred_category not in valid_categories:
        preferred_category = ''

    max_age = 30 * 24 * 60 * 60  # 30 days
    response.set_cookie('theme', theme, max_age=max_age, samesite='Lax')
    if preferred_category:
        response.set_cookie('preferred_category', preferred_category, max_age=max_age, samesite='Lax')
    else:
        response.delete_cookie('preferred_category')

    messages.success(request, 'Your preferences have been saved.')
    return response


@login_required
def analyze(request):
    """Protected Resume Analyzer: upload PDF, extract text with pypdf, and store matched skills."""
    _init_analysis_session_keys(request.session)

    if request.method == 'POST':
        form = ResumeUploadForm(request.POST, request.FILES)
        if form.is_valid():
            uploaded_file = form.cleaned_data['file']
            ok, extracted_text, err_msg = extract_text_from_pdf(uploaded_file)

            with transaction.atomic():
                resume = Resume.objects.create(
                    user=request.user,
                    file=uploaded_file,
                    original_filename=uploaded_file.name,
                    extracted_text=extracted_text,
                    analysis_status='COMPLETED' if ok else 'FAILED',
                )

                if ok:
                    skill_names = extract_skills_from_text(extracted_text)
                    skills_by_name = {
                        s.name: s for s in Skill.objects.filter(name__in=skill_names)
                    }
                    for name in skill_names:
                        skill_obj = skills_by_name.get(name)
                        if skill_obj:
                            ResumeSkill.objects.get_or_create(resume=resume, skill=skill_obj)

                    request.session['last_analyzed_resume_id'] = resume.id
                    request.session['session_analysis_count'] = (
                        request.session.get('session_analysis_count', 0) + 1
                    )

                    generate_recommendations_for_resume(resume)

                    if skill_names:
                        messages.success(
                            request,
                            f'Resume analyzed successfully. Identified {len(skill_names)} technical skill(s).',
                        )
                    else:
                        messages.info(
                            request,
                            'PDF text extracted successfully, but no matching technical skills were detected.',
                        )
                    return redirect('portal:resume_results', pk=resume.id)

                messages.warning(request, err_msg)

            return redirect(f"{reverse('portal:analyze')}?resume_id={resume.id}")

        messages.error(request, 'Resume upload failed. Please fix the validation errors below.')
    else:
        form = ResumeUploadForm()

    selected_resume = None
    resume_id = request.GET.get('resume_id')
    if resume_id:
        selected_resume = (
            Resume.objects.filter(pk=resume_id, user=request.user)
            .prefetch_related('skills')
            .first()
        )

    extracted_skills = selected_resume.skills.all() if selected_resume else []
    return render(request, 'portal/analyze.html', {
        'active_page': 'analyze',
        'form': form,
        'selected_resume': selected_resume,
        'extracted_skills': extracted_skills,
    })


@login_required
def download_resume(request, pk):
    """Serve a user's own uploaded PDF resume securely after ownership verification."""
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    if not resume.file or not resume.file.storage.exists(resume.file.name):
        raise Http404('Resume file could not be found on the server.')

    return FileResponse(
        resume.file.open('rb'),
        as_attachment=True,
        filename=resume.original_filename,
    )


@login_required
@require_POST
def delete_resume(request, pk):
    """Delete a user's own resume record, its stored PDF file, and cascaded relations."""
    resume = get_object_or_404(Resume, pk=pk, user=request.user)
    filename = resume.original_filename
    if resume.file and resume.file.storage.exists(resume.file.name):
        resume.file.delete(save=False)
    resume.delete()
    messages.success(request, f'Resume "{filename}" has been deleted.')
    return redirect('portal:history')


@job_seeker_required
def profile_view(request):
    """Allow a Job Seeker to view and update their profile details and profile image."""
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = UserProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, 'Profile updated successfully.')
            return redirect('portal:profile')
        messages.error(request, 'Please correct the errors below.')
    else:
        form = UserProfileForm(instance=request.user)

    return render(request, 'portal/profile.html', {
        'active_page': 'profile',
        'form': form,
        'image_form': ProfileImageForm(),
        'user_profile': user_profile,
    })


def _profile_redirect_target(user):
    """Return the appropriate profile page URL name for the user's role."""
    if is_employer_user(user):
        return 'portal:employer_company_profile'
    if user.is_staff:
        return 'portal:admin_dashboard'
    return 'portal:profile'


@login_required
@require_POST
def upload_profile_image(request):
    """Upload or replace the authenticated user's profile image and remove the old file safely."""
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
    form = ProfileImageForm(request.POST, request.FILES)
    if form.is_valid():
        old_file = user_profile.profile_image if user_profile.profile_image else None
        old_name = old_file.name if old_file else ''

        user_profile.profile_image = form.cleaned_data['profile_image']
        user_profile.save()

        if old_file and old_name and old_name != user_profile.profile_image.name:
            if old_file.storage.exists(old_name):
                old_file.storage.delete(old_name)

        messages.success(request, 'Profile image updated successfully.')
    else:
        for err in form.errors.get('profile_image', ['Invalid image file.']):
            messages.error(request, err)

    return redirect(_profile_redirect_target(request.user))


@login_required
@require_POST
def remove_profile_image(request):
    """Remove the authenticated user's profile image and delete the stored file."""
    user_profile = UserProfile.objects.filter(user=request.user).first()
    if user_profile and user_profile.profile_image:
        old_name = user_profile.profile_image.name
        storage = user_profile.profile_image.storage
        user_profile.profile_image = None
        user_profile.save(update_fields=['profile_image', 'updated_at'])
        if old_name and storage.exists(old_name):
            storage.delete(old_name)
        messages.info(request, 'Profile image removed. Default avatar restored.')
    else:
        messages.info(request, 'No custom profile image to remove.')

    return redirect(_profile_redirect_target(request.user))


@login_required
def results(request, pk=None):
    """Protected Recommendation Results page displaying top-5 matches for a user's resume."""
    resume = None
    if pk is not None:
        resume = get_object_or_404(Resume.objects.prefetch_related('skills'), pk=pk, user=request.user)
    else:
        last_id = request.session.get('last_analyzed_resume_id')
        if last_id:
            resume = Resume.objects.filter(pk=last_id, user=request.user).prefetch_related('skills').first()
        if resume is None:
            resume = Resume.objects.filter(user=request.user).prefetch_related('skills').first()

    if resume is None:
        messages.info(request, 'Upload and analyze a PDF resume first to view job recommendations.')
        return redirect('portal:analyze')

    recommendations = list(
        Recommendation.objects.filter(resume=resume)
        .select_related('job', 'job__employer', 'job__employer__user')
        .order_by('-match_score', 'job_id')
    )
    existing_apps = {
        app.job_id: app.id
        for app in JobApplication.objects.filter(applicant=request.user)
    }
    for rec in recommendations:
        rec.level = get_recommendation_level(rec.match_score)
        rec.can_apply = rec.job.is_accepting_applications()
        rec.existing_app_id = existing_apps.get(rec.job_id)

    evaluated_jobs_count = Job.objects.filter(is_active=True).count()
    highest_score = recommendations[0].match_score if recommendations else 0.0
    extracted_skills = list(resume.skills.all())

    return render(request, 'portal/results.html', {
        'active_page': 'results',
        'resume': resume,
        'extracted_skills': extracted_skills,
        'recommendations': recommendations,
        'evaluated_jobs_count': evaluated_jobs_count,
        'highest_score': highest_score,
    })


@login_required
def history(request):
    """Protected paginated Analysis History page (5 records per page) scoped to request.user."""
    user_resumes = (
        Resume.objects.filter(user=request.user)
        .annotate(
            skill_count=Count('skills', distinct=True),
            top_score=Max('recommendations__match_score'),
        )
        .order_by('-uploaded_at')
    )
    paginator = Paginator(user_resumes, 5)
    page_obj = paginator.get_page(request.GET.get('page', 1))

    return render(request, 'portal/history.html', {
        'active_page': 'history',
        'page_obj': page_obj,
        'resumes': page_obj.object_list,
    })
