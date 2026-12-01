from django.contrib import admin
from django.db.models import Count

from .forms import JobForm
from .models import (
    ApplicationStatusHistory,
    EmployerProfile,
    Interview,
    Job,
    JobApplication,
    JobSkill,
    Recommendation,
    Resume,
    ResumeSkill,
    Skill,
    UserProfile,
)


class JobSkillInline(admin.TabularInline):
    """Inline editor for associating required skills with a job profile."""

    model = JobSkill
    extra = 1
    autocomplete_fields = ('skill',)


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ('id', 'name')
    search_fields = ('name',)
    ordering = ('name',)


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    form = JobForm
    list_display = (
        'id',
        'title',
        'category',
        'experience_level',
        'is_active',
        'required_skill_count',
        'updated_at',
    )
    list_filter = ('category', 'experience_level', 'is_active')
    search_fields = ('title', 'description', 'skills__name')
    ordering = ('id',)
    inlines = [JobSkillInline]

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(skill_total=Count('skills', distinct=True))

    @admin.display(description='Skills', ordering='skill_total')
    def required_skill_count(self, obj):
        return obj.skill_total


@admin.register(JobSkill)
class JobSkillAdmin(admin.ModelAdmin):
    list_display = ('id', 'job', 'skill')
    list_filter = ('job__category',)
    search_fields = ('job__title', 'skill__name')
    ordering = ('job__id', 'skill__name')


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ('id', 'original_filename', 'user', 'analysis_status', 'uploaded_at')
    list_filter = ('analysis_status', 'uploaded_at')
    search_fields = ('original_filename', 'user__username')
    ordering = ('-uploaded_at',)


@admin.register(ResumeSkill)
class ResumeSkillAdmin(admin.ModelAdmin):
    list_display = ('id', 'resume', 'skill')
    search_fields = ('resume__original_filename', 'skill__name')
    ordering = ('resume__id', 'skill__name')


@admin.register(Recommendation)
class RecommendationAdmin(admin.ModelAdmin):
    list_display = ('id', 'resume', 'job', 'match_score', 'created_at')
    list_filter = ('job__category', 'created_at')
    search_fields = ('resume__original_filename', 'job__title')
    ordering = ('-match_score', 'job__id')


@admin.register(EmployerProfile)
class EmployerProfileAdmin(admin.ModelAdmin):
    list_display = ('id', 'company_name', 'user', 'company_location', 'approval_status', 'created_at')
    list_filter = ('approval_status',)
    search_fields = ('company_name', 'user__username', 'company_email')


@admin.register(JobApplication)
class JobApplicationAdmin(admin.ModelAdmin):
    list_display = ('id', 'full_name', 'job_title_snapshot', 'company_name_snapshot', 'match_score_snapshot', 'status', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('full_name', 'email', 'job_title_snapshot', 'company_name_snapshot')


@admin.register(ApplicationStatusHistory)
class ApplicationStatusHistoryAdmin(admin.ModelAdmin):
    list_display = ('id', 'application', 'previous_status', 'new_status', 'changed_by', 'created_at')
    list_filter = ('new_status',)


@admin.register(Interview)
class InterviewAdmin(admin.ModelAdmin):
    list_display = ('id', 'application', 'mode', 'scheduled_at', 'reschedule_count')
    list_filter = ('mode',)


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'profile_image', 'updated_at')
    search_fields = ('user__username',)
