import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


def resume_upload_path(instance, filename):
    """Generate a safe, unique stored filename under media/resumes/."""
    return f'resumes/{uuid.uuid4().hex}.pdf'


def application_resume_copy_path(instance, filename):
    """Generate a safe, unique stored filename for immutable submitted resume copies."""
    return f'applications/resumes/{uuid.uuid4().hex}.pdf'


def application_pdf_path(instance, filename):
    """Generate a safe, unique stored filename for generated application PDFs."""
    return f'applications/pdfs/{uuid.uuid4().hex}.pdf'


def profile_image_upload_path(instance, filename):
    """Generate a safe, unique stored filename under media/profile_images/."""
    ext = (filename.rsplit('.', 1)[-1] if '.' in filename else 'png').lower()
    if ext not in {'jpg', 'jpeg', 'png'}:
        ext = 'png'
    return f'profile_images/{uuid.uuid4().hex}.{ext}'


class UserProfile(models.Model):
    """Lightweight 1:1 extension of Django User for storing user profile images."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='user_profile',
    )
    profile_image = models.ImageField(
        upload_to=profile_image_upload_path,
        blank=True,
        null=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'Profile ({self.user.username})'


class Skill(models.Model):
    """Normalized technical skill entity."""

    name = models.CharField(max_length=100, unique=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class EmployerProfile(models.Model):
    """Company profile associated with an Employer user account."""

    APPROVAL_CHOICES = [
        ('PENDING', 'Pending'),
        ('APPROVED', 'Approved'),
        ('REJECTED', 'Rejected'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='employer_profile',
    )
    company_name = models.CharField(max_length=150)
    company_email = models.EmailField()
    company_website = models.URLField(blank=True, default='')
    company_description = models.TextField(blank=True, default='')
    company_location = models.CharField(max_length=120)
    approval_status = models.CharField(
        max_length=20,
        choices=APPROVAL_CHOICES,
        default='PENDING',
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['company_name', 'id']

    def __str__(self):
        return f'{self.company_name} ({self.approval_status})'


class Job(models.Model):
    """Predefined AI and Data Science career profile."""

    CATEGORY_CHOICES = [
        ('Data Science and Analytics', 'Data Science and Analytics'),
        ('Artificial Intelligence and Machine Learning', 'Artificial Intelligence and Machine Learning'),
        ('Computer Vision', 'Computer Vision'),
        ('NLP and Generative AI', 'NLP and Generative AI'),
        ('Data Engineering and MLOps', 'Data Engineering and MLOps'),
        ('Research and Emerging AI', 'Research and Emerging AI'),
    ]

    EXPERIENCE_CHOICES = [
        ('Entry Level', 'Entry Level'),
        ('Mid Level', 'Mid Level'),
        ('Senior Level', 'Senior Level'),
    ]

    EMPLOYMENT_TYPE_CHOICES = [
        ('Full-time', 'Full-time'),
        ('Part-time', 'Part-time'),
        ('Internship', 'Internship'),
        ('Contract', 'Contract'),
    ]

    employer = models.ForeignKey(
        EmployerProfile,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='jobs',
    )
    title = models.CharField(max_length=150, unique=True)
    category = models.CharField(max_length=100, choices=CATEGORY_CHOICES)
    description = models.TextField()
    experience_level = models.CharField(
        max_length=50,
        choices=EXPERIENCE_CHOICES,
        default='Mid Level',
    )
    location = models.CharField(max_length=120, default='Remote / Bengaluru')
    employment_type = models.CharField(
        max_length=40,
        choices=EMPLOYMENT_TYPE_CHOICES,
        default='Full-time',
    )
    application_deadline = models.DateField(null=True, blank=True)
    accepts_applications = models.BooleanField(default=True)
    is_active = models.BooleanField(default=True)
    skills = models.ManyToManyField(Skill, through='JobSkill', related_name='jobs')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.title

    def is_accepting_applications(self):
        """Check all eligibility criteria for accepting new applications."""
        if not (self.is_active and self.accepts_applications and self.employer_id):
            return False
        if self.employer.approval_status != 'APPROVED' or not self.employer.user.is_active:
            return False
        if self.application_deadline and self.application_deadline < timezone.localdate():
            return False
        return True


class JobSkill(models.Model):
    """Associative entity linking a Job to a required Skill."""

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name='job_skills')
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name='skill_jobs')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['job', 'skill'], name='unique_job_skill'),
        ]

    def __str__(self):
        return f'{self.job.title} - {self.skill.name}'


class Resume(models.Model):
    """User-uploaded PDF resume and extracted text record."""

    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('COMPLETED', 'Completed'),
        ('FAILED', 'Failed'),
    ]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='resumes',
    )
    file = models.FileField(upload_to=resume_upload_path)
    original_filename = models.CharField(max_length=255)
    extracted_text = models.TextField(blank=True, default='')
    analysis_status = models.CharField(
        max_length=30,
        choices=STATUS_CHOICES,
        default='PENDING',
    )
    skills = models.ManyToManyField(Skill, through='ResumeSkill', related_name='resumes')
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-uploaded_at']

    def __str__(self):
        return f'{self.original_filename} ({self.user.username})'


class ResumeSkill(models.Model):
    """Associative entity linking a Resume to an extracted Skill."""

    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name='resume_skills')
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name='skill_resumes')

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['resume', 'skill'], name='unique_resume_skill'),
        ]

    def __str__(self):
        return f'{self.resume.original_filename} - {self.skill.name}'


class Recommendation(models.Model):
    """Compatibility score and skill-gap snapshot for a Resume-Job pair."""

    resume = models.ForeignKey(Resume, on_delete=models.CASCADE, related_name='recommendations')
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name='recommendations')
    match_score = models.FloatField()
    matched_skills = models.JSONField(default=list)
    missing_skills = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-match_score', 'job_id']
        constraints = [
            models.UniqueConstraint(
                fields=['resume', 'job'],
                name='unique_resume_job_recommendation',
            ),
            models.CheckConstraint(
                condition=models.Q(match_score__gte=0.0) & models.Q(match_score__lte=100.0),
                name='check_match_score_range',
            ),
        ]

    def __str__(self):
        return f'{self.resume.original_filename} -> {self.job.title} ({self.match_score}%)'


class JobApplication(models.Model):
    """Submitted job application with immutable snapshots, generated PDF, and status tracking."""

    STATUS_SUBMITTED = 'Submitted'
    STATUS_UNDER_REVIEW = 'Under Review'
    STATUS_SHORTLISTED = 'Shortlisted'
    STATUS_INTERVIEW_SCHEDULED = 'Interview Scheduled'
    STATUS_SELECTED = 'Selected'
    STATUS_REJECTED = 'Rejected'
    STATUS_WITHDRAWN = 'Withdrawn'

    STATUS_CHOICES = [
        (STATUS_SUBMITTED, 'Submitted'),
        (STATUS_UNDER_REVIEW, 'Under Review'),
        (STATUS_SHORTLISTED, 'Shortlisted'),
        (STATUS_INTERVIEW_SCHEDULED, 'Interview Scheduled'),
        (STATUS_SELECTED, 'Selected'),
        (STATUS_REJECTED, 'Rejected'),
        (STATUS_WITHDRAWN, 'Withdrawn'),
    ]

    FINAL_STATUSES = {STATUS_SELECTED, STATUS_REJECTED, STATUS_WITHDRAWN}

    VALID_TRANSITIONS = {
        STATUS_SUBMITTED: [STATUS_UNDER_REVIEW, STATUS_REJECTED],
        STATUS_UNDER_REVIEW: [STATUS_SHORTLISTED, STATUS_REJECTED],
        STATUS_SHORTLISTED: [STATUS_INTERVIEW_SCHEDULED, STATUS_SELECTED, STATUS_REJECTED],
        STATUS_INTERVIEW_SCHEDULED: [STATUS_SELECTED, STATUS_REJECTED],
        STATUS_SELECTED: [],
        STATUS_REJECTED: [],
        STATUS_WITHDRAWN: [],
    }

    applicant = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='applications',
    )
    job = models.ForeignKey(
        Job,
        on_delete=models.PROTECT,
        related_name='applications',
    )
    employer = models.ForeignKey(
        EmployerProfile,
        on_delete=models.PROTECT,
        related_name='applications',
    )
    resume = models.ForeignKey(
        Resume,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='applications',
    )

    # Personal, educational, and professional fields
    full_name = models.CharField(max_length=150)
    email = models.EmailField()
    phone = models.CharField(max_length=30)
    current_location = models.CharField(max_length=120)
    highest_qualification = models.CharField(max_length=120)
    university = models.CharField(max_length=150)
    graduation_year = models.PositiveIntegerField()
    work_experience = models.CharField(max_length=120)
    github_url = models.URLField(blank=True, default='')
    linkedin_url = models.URLField(blank=True, default='')
    statement_of_interest = models.TextField()
    consent_given = models.BooleanField(default=False)

    # Immutable submission snapshots
    job_title_snapshot = models.CharField(max_length=150)
    company_name_snapshot = models.CharField(max_length=150)
    original_resume_filename = models.CharField(max_length=255)
    resume_copy = models.FileField(upload_to=application_resume_copy_path, blank=True, null=True)
    extracted_skills_snapshot = models.JSONField(default=list)
    matched_skills_snapshot = models.JSONField(default=list)
    missing_skills_snapshot = models.JSONField(default=list)
    match_score_snapshot = models.FloatField()
    application_pdf = models.FileField(upload_to=application_pdf_path, blank=True, null=True)

    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default=STATUS_SUBMITTED)
    has_unread_update = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['applicant', 'job'],
                name='unique_applicant_job_application',
            ),
            models.CheckConstraint(
                condition=models.Q(match_score_snapshot__gte=0.0) & models.Q(match_score_snapshot__lte=100.0),
                name='check_app_match_score_range',
            ),
            models.CheckConstraint(
                condition=models.Q(graduation_year__gte=1950) & models.Q(graduation_year__lte=2100),
                name='check_app_grad_year_range',
            ),
        ]

    def __str__(self):
        return f'APP-{self.pk}: {self.full_name} -> {self.job_title_snapshot} ({self.status})'

    def can_withdraw(self):
        return self.status not in self.FINAL_STATUSES

    def allowed_next_statuses(self):
        return self.VALID_TRANSITIONS.get(self.status, [])


class ApplicationStatusHistory(models.Model):
    """Audit trail of every status change for a JobApplication."""

    application = models.ForeignKey(
        JobApplication,
        on_delete=models.CASCADE,
        related_name='status_history',
    )
    previous_status = models.CharField(max_length=30, blank=True, default='')
    new_status = models.CharField(max_length=30)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='status_changes',
    )
    candidate_remarks = models.TextField(blank=True, default='')
    private_notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']

    def __str__(self):
        return f'APP-{self.application_id}: {self.previous_status} -> {self.new_status}'


class Interview(models.Model):
    """Scheduled interview details linked to a JobApplication."""

    MODE_ONLINE = 'Online'
    MODE_OFFLINE = 'Offline'
    MODE_CHOICES = [
        (MODE_ONLINE, 'Online'),
        (MODE_OFFLINE, 'Offline'),
    ]

    application = models.OneToOneField(
        JobApplication,
        on_delete=models.CASCADE,
        related_name='interview',
    )
    scheduled_at = models.DateTimeField()
    mode = models.CharField(max_length=20, choices=MODE_CHOICES, default=MODE_ONLINE)
    meeting_link = models.URLField(blank=True, default='')
    venue = models.CharField(max_length=200, blank=True, default='')
    instructions = models.TextField(blank=True, default='')
    reschedule_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['scheduled_at']

    def __str__(self):
        return f'Interview for APP-{self.application_id} ({self.mode})'
