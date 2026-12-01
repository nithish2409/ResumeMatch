from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.utils import timezone
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader

from .models import EmployerProfile, Interview, Job, JobApplication, Skill

User = get_user_model()

MAX_RESUME_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_PROFILE_IMAGE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_EXTENSIONS = ('.jpg', '.jpeg', '.png')
ALLOWED_IMAGE_FORMATS = {'JPEG', 'PNG'}


class ResumeUploadForm(forms.Form):
    """Form for validating user-uploaded PDF resumes on the backend."""

    file = forms.FileField(
        label='Choose a PDF Resume (.pdf)',
        help_text='Maximum file size: 5 MB. Text-based PDF files only.',
    )

    def clean_file(self):
        uploaded_file = self.cleaned_data.get('file')
        if not uploaded_file:
            raise forms.ValidationError('Please select a PDF file to upload.')

        if uploaded_file.size == 0:
            raise forms.ValidationError('The uploaded file is empty.')

        if uploaded_file.size > MAX_RESUME_SIZE_BYTES:
            raise forms.ValidationError('File size exceeds the 5 MB limit.')

        filename = (uploaded_file.name or '').lower()
        if not filename.endswith('.pdf'):
            raise forms.ValidationError('Only PDF (.pdf) files are supported.')

        uploaded_file.seek(0)
        header = uploaded_file.read(5)
        uploaded_file.seek(0)
        if header != b'%PDF-':
            raise forms.ValidationError('The uploaded file is not a valid PDF document.')

        try:
            reader = PdfReader(uploaded_file)
            if len(reader.pages) == 0:
                raise forms.ValidationError('The uploaded PDF contains no pages.')
        except forms.ValidationError:
            raise
        except Exception:
            raise forms.ValidationError('The uploaded PDF file is corrupted or unreadable.')
        finally:
            uploaded_file.seek(0)

        return uploaded_file


class JobForm(forms.ModelForm):
    """ModelForm for validating Job profile creation and updates."""

    class Meta:
        model = Job
        fields = ['title', 'category', 'experience_level', 'description', 'is_active']

    def clean_title(self):
        title = (self.cleaned_data.get('title') or '').strip()
        if not title:
            raise forms.ValidationError('Job title is required.')
        qs = Job.objects.filter(title__iexact=title)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A job profile with this title already exists.')
        return title

    def clean_description(self):
        description = (self.cleaned_data.get('description') or '').strip()
        if len(description) < 10:
            raise forms.ValidationError('Description must be at least 10 characters long.')
        return description


class AdminJobForm(JobForm):
    """Extended Job ModelForm for custom admin interface with required technical skills."""

    skills = forms.ModelMultipleChoiceField(
        queryset=Skill.objects.order_by('name'),
        widget=forms.CheckboxSelectMultiple,
        required=True,
        error_messages={'required': 'Select at least one required technical skill.'},
    )

    class Meta(JobForm.Meta):
        fields = [
            'employer',
            'title',
            'category',
            'experience_level',
            'location',
            'employment_type',
            'application_deadline',
            'accepts_applications',
            'description',
            'is_active',
            'skills',
        ]
        widgets = {
            'application_deadline': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['employer'].queryset = EmployerProfile.objects.order_by('company_name')
        self.fields['employer'].required = False
        if self.instance and self.instance.pk:
            self.fields['skills'].initial = self.instance.skills.all()


class SkillForm(forms.ModelForm):
    """ModelForm for creating and editing technical skills with case-insensitive uniqueness."""

    class Meta:
        model = Skill
        fields = ['name']

    def clean_name(self):
        name = (self.cleaned_data.get('name') or '').strip()
        if not name:
            raise forms.ValidationError('Skill name is required.')
        qs = Skill.objects.filter(name__iexact=name)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError('A technical skill with this name already exists.')
        return name


class SignUpForm(UserCreationForm):
    """Public registration form for Job Seeker accounts."""

    email = forms.EmailField(required=True, help_text='Required. Enter a valid email address.')

    class Meta:
        model = User
        fields = ['username', 'email']

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('An account with this email address already exists.')
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data['email']
        user.is_staff = False
        user.is_superuser = False
        if commit:
            user.save()
        return user


class EmployerSignUpForm(SignUpForm):
    """Public registration form for Employer accounts (created in PENDING approval state)."""

    company_name = forms.CharField(max_length=150, required=True)
    company_email = forms.EmailField(required=True)
    company_website = forms.URLField(required=False)
    company_location = forms.CharField(max_length=120, required=True)
    company_description = forms.CharField(widget=forms.Textarea(attrs={'rows': 3}), required=False)

    class Meta(SignUpForm.Meta):
        fields = [
            'username',
            'email',
            'company_name',
            'company_email',
            'company_website',
            'company_location',
            'company_description',
        ]


class EmployerProfileForm(forms.ModelForm):
    """ModelForm for updating company profile details."""

    class Meta:
        model = EmployerProfile
        fields = [
            'company_name',
            'company_email',
            'company_website',
            'company_location',
            'company_description',
        ]


class UserProfileForm(forms.ModelForm):
    """ModelForm for Job Seeker profile management."""

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip().lower()
        if not email:
            raise forms.ValidationError('Email address is required.')
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Another account already uses this email address.')
        return email


class ProfileImageForm(forms.Form):
    """Form for validating uploaded profile images (JPG, JPEG, PNG up to 5 MB)."""

    profile_image = forms.ImageField(
        label='Profile Image (JPG, JPEG, PNG — max 5 MB)',
        required=True,
    )

    def clean_profile_image(self):
        image = self.cleaned_data.get('profile_image')
        if not image:
            raise forms.ValidationError('Please select an image file.')

        if image.size == 0:
            raise forms.ValidationError('The uploaded image file is empty.')

        if image.size > MAX_PROFILE_IMAGE_SIZE_BYTES:
            raise forms.ValidationError('Image file size exceeds the 5 MB limit.')

        filename = (image.name or '').lower()
        if not filename.endswith(ALLOWED_IMAGE_EXTENSIONS):
            raise forms.ValidationError('Only JPG, JPEG, and PNG images are allowed.')

        try:
            image.seek(0)
            with Image.open(image) as img:
                img.verify()
                img_format = (img.format or '').upper()
            if img_format not in ALLOWED_IMAGE_FORMATS:
                raise forms.ValidationError('Uploaded file is not a valid JPG or PNG image.')
        except forms.ValidationError:
            raise
        except (UnidentifiedImageError, Exception):
            raise forms.ValidationError('The uploaded file is not a valid or readable image.')
        finally:
            try:
                image.seek(0)
            except Exception:
                pass

        return image


class JobApplicationForm(forms.ModelForm):
    """Form for submitting a job application with candidate details and explicit consent."""

    consent_given = forms.BooleanField(
        required=True,
        error_messages={
            'required': 'You must consent to share your application and resume with the employer.',
        },
    )

    class Meta:
        model = JobApplication
        fields = [
            'full_name',
            'email',
            'phone',
            'current_location',
            'highest_qualification',
            'university',
            'graduation_year',
            'work_experience',
            'github_url',
            'linkedin_url',
            'statement_of_interest',
            'consent_given',
        ]
        widgets = {
            'statement_of_interest': forms.Textarea(attrs={'rows': 4}),
        }

    def clean_graduation_year(self):
        year = self.cleaned_data.get('graduation_year')
        if year is None or year < 1950 or year > 2100:
            raise forms.ValidationError('Enter a valid graduation year between 1950 and 2100.')
        return year

    def clean_statement_of_interest(self):
        text = (self.cleaned_data.get('statement_of_interest') or '').strip()
        if len(text) < 20:
            raise forms.ValidationError('Statement of interest must be at least 20 characters.')
        return text


class ApplicationStatusUpdateForm(forms.Form):
    """Form for Employer application status updates with remarks and private notes."""

    new_status = forms.ChoiceField(choices=JobApplication.STATUS_CHOICES)
    candidate_remarks = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 2}),
        label='Candidate-Facing Remarks',
    )
    private_notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'rows': 2}),
        label='Private Employer Notes',
    )


class InterviewScheduleForm(forms.ModelForm):
    """Form for scheduling or rescheduling an interview with future-time validation."""

    scheduled_at = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={'type': 'datetime-local'}),
        input_formats=['%Y-%m-%dT%H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M'],
    )

    class Meta:
        model = Interview
        fields = ['scheduled_at', 'mode', 'meeting_link', 'venue', 'instructions']
        widgets = {
            'instructions': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_scheduled_at(self):
        dt = self.cleaned_data.get('scheduled_at')
        if dt is None:
            raise forms.ValidationError('Interview date and time are required.')
        if timezone.is_naive(dt):
            dt = timezone.make_aware(dt, timezone.get_current_timezone())
        if dt <= timezone.now():
            raise forms.ValidationError('Interview date and time must be in the future.')
        return dt

    def clean(self):
        cleaned = super().clean()
        mode = cleaned.get('mode')
        meeting_link = (cleaned.get('meeting_link') or '').strip()
        venue = (cleaned.get('venue') or '').strip()
        if mode == Interview.MODE_ONLINE and not meeting_link:
            self.add_error('meeting_link', 'Meeting link is required for Online interviews.')
        if mode == Interview.MODE_OFFLINE and not venue:
            self.add_error('venue', 'Physical venue is required for Offline interviews.')
        return cleaned
