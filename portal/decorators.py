from functools import wraps

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden


def is_employer_user(user):
    """Return True if the authenticated user has an EmployerProfile and is not staff."""
    return bool(user.is_authenticated and not user.is_staff and hasattr(user, 'employer_profile'))


def is_job_seeker_user(user):
    """Return True if the authenticated user is a normal Job Seeker (neither staff nor employer)."""
    return bool(user.is_authenticated and not user.is_staff and not hasattr(user, 'employer_profile'))


def get_role_dashboard_url(user):
    """Return the named URL for the user's role-specific dashboard."""
    if user.is_staff:
        return 'portal:admin_dashboard'
    if hasattr(user, 'employer_profile'):
        return 'portal:employer_dashboard'
    return 'portal:dashboard'


def admin_required(view_func):
    """Require an authenticated staff/administrator user; return 403 for others."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            return HttpResponseForbidden('Administrator access is required.')
        return view_func(request, *args, **kwargs)
    return _wrapped


def employer_required(view_func):
    """Require an active, approved Employer user; return 403 otherwise."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not is_employer_user(request.user):
            return HttpResponseForbidden('Employer access is required.')
        profile = request.user.employer_profile
        if profile.approval_status != 'APPROVED' or not request.user.is_active:
            return HttpResponseForbidden('Your employer account is not approved or is inactive.')
        return view_func(request, *args, **kwargs)
    return _wrapped


def job_seeker_required(view_func):
    """Require a Job Seeker account; return 403 for Employers or Administrators."""
    @wraps(view_func)
    @login_required
    def _wrapped(request, *args, **kwargs):
        if not is_job_seeker_user(request.user):
            return HttpResponseForbidden('Job Seeker access is required.')
        return view_func(request, *args, **kwargs)
    return _wrapped
