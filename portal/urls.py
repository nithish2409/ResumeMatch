from django.urls import path

from . import admin_views, application_views, employer_views, views

app_name = 'portal'

urlpatterns = [
    # Public & Auth
    path('', views.home, name='home'),
    path('jobs/', views.ExploreJobsView.as_view(), name='explore_jobs'),
    path('api/jobs/', views.jobs_api, name='jobs_api'),
    path('jobs/<int:pk>/', views.JobDetailView.as_view(), name='job_detail'),
    path('login/', views.login_view, name='login'),
    path('signup/', views.signup_view, name='signup'),
    path('signup/employer/', views.employer_signup_view, name='employer_signup'),
    path('logout/', views.logout_view, name='logout'),

    # Job Seeker Portal
    path('dashboard/', views.dashboard, name='dashboard'),
    path('profile/', views.profile_view, name='profile'),
    path('profile/image/upload/', views.upload_profile_image, name='upload_profile_image'),
    path('profile/image/remove/', views.remove_profile_image, name='remove_profile_image'),
    path('preferences/', views.update_preferences, name='update_preferences'),
    path('analyze/', views.analyze, name='analyze'),
    path('resumes/<int:pk>/download/', views.download_resume, name='download_resume'),
    path('resumes/<int:pk>/delete/', views.delete_resume, name='delete_resume'),
    path('results/', views.results, name='results'),
    path('results/<int:pk>/', views.results, name='resume_results'),
    path('history/', views.history, name='history'),

    # Job Applications & Document Access
    path('jobs/<int:job_pk>/apply/', application_views.apply_for_job, name='apply_for_job'),
    path('applications/', application_views.my_applications, name='my_applications'),
    path('applications/<int:pk>/', application_views.application_detail, name='application_detail'),
    path('applications/<int:pk>/withdraw/', application_views.withdraw_application, name='withdraw_application'),
    path('applications/<int:pk>/pdf/', application_views.download_application_pdf, name='download_application_pdf'),
    path('applications/<int:pk>/resume/', application_views.download_application_resume, name='download_application_resume'),

    # Employer Portal
    path('employer/', employer_views.employer_dashboard, name='employer_dashboard'),
    path('employer/jobs/', employer_views.employer_jobs, name='employer_jobs'),
    path('employer/applications/', employer_views.employer_applications, name='employer_applications'),
    path('employer/applications/<int:pk>/', employer_views.employer_application_detail, name='employer_application_detail'),
    path('employer/applications/<int:pk>/status/', employer_views.employer_update_status, name='employer_update_status'),
    path('employer/applications/<int:pk>/interview/', employer_views.employer_schedule_interview, name='employer_schedule_interview'),
    path('employer/shortlisted/', employer_views.employer_shortlisted, name='employer_shortlisted'),
    path('employer/interviews/', employer_views.employer_interviews, name='employer_interviews'),
    path('employer/reports/', employer_views.employer_reports, name='employer_reports'),
    path('employer/reports/csv/', employer_views.employer_reports_csv, name='employer_reports_csv'),
    path('employer/profile/', employer_views.employer_company_profile, name='employer_company_profile'),

    # Custom Administrator Module
    path('admin-portal/', admin_views.admin_dashboard, name='admin_dashboard'),
    path('admin-portal/jobs/', admin_views.admin_jobs, name='admin_jobs'),
    path('admin-portal/jobs/add/', admin_views.admin_job_create, name='admin_job_create'),
    path('admin-portal/jobs/<int:pk>/edit/', admin_views.admin_job_edit, name='admin_job_edit'),
    path('admin-portal/jobs/<int:pk>/toggle/', admin_views.admin_job_toggle, name='admin_job_toggle'),
    path('admin-portal/jobs/<int:pk>/delete/', admin_views.admin_job_delete, name='admin_job_delete'),
    path('admin-portal/skills/', admin_views.admin_skills, name='admin_skills'),
    path('admin-portal/skills/add/', admin_views.admin_skill_create, name='admin_skill_create'),
    path('admin-portal/skills/<int:pk>/edit/', admin_views.admin_skill_edit, name='admin_skill_edit'),
    path('admin-portal/skills/<int:pk>/delete/', admin_views.admin_skill_delete, name='admin_skill_delete'),
    path('admin-portal/users/', admin_views.admin_users, name='admin_users'),
    path('admin-portal/users/<int:pk>/toggle/', admin_views.admin_user_toggle, name='admin_user_toggle'),
    path('admin-portal/users/<int:pk>/delete/', admin_views.admin_user_delete, name='admin_user_delete'),
    path('admin-portal/employers/', admin_views.admin_employers, name='admin_employers'),
    path('admin-portal/employers/<int:pk>/approve/', admin_views.admin_employer_approve, name='admin_employer_approve'),
    path('admin-portal/employers/<int:pk>/reject/', admin_views.admin_employer_reject, name='admin_employer_reject'),
    path('admin-portal/employers/<int:pk>/toggle/', admin_views.admin_employer_toggle, name='admin_employer_toggle'),
    path('admin-portal/employers/<int:pk>/edit/', admin_views.admin_employer_edit, name='admin_employer_edit'),
    path('admin-portal/applications/', admin_views.admin_applications, name='admin_applications'),
    path('admin-portal/analytics/', admin_views.admin_analytics, name='admin_analytics'),
    path('admin-portal/export/', admin_views.admin_export, name='admin_export'),
    path('admin-portal/export/csv/', admin_views.admin_export_csv, name='admin_export_csv'),
]
