from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction

from portal.models import EmployerProfile, Job

User = get_user_model()

FICTIONAL_EMPLOYERS = [
    {
        'username': 'demo_emp_analytics',
        'email': 'hr@northstar-analytics.example',
        'company_name': 'NorthStar Analytics (Demo Employer)',
        'company_email': 'careers@northstar-analytics.example',
        'company_website': 'https://northstar-analytics.example',
        'company_location': 'Bengaluru, India',
        'company_description': 'Fictional demonstration employer specializing in Data Science and Business Intelligence.',
        'category': 'Data Science and Analytics',
    },
    {
        'username': 'demo_emp_aiml',
        'email': 'hr@apex-aiml.example',
        'company_name': 'Apex AI Systems (Demo Employer)',
        'company_email': 'talent@apex-aiml.example',
        'company_website': 'https://apex-aiml.example',
        'company_location': 'Hyderabad, India',
        'company_description': 'Fictional demonstration employer building production Machine Learning and AI applications.',
        'category': 'Artificial Intelligence and Machine Learning',
    },
    {
        'username': 'demo_emp_vision',
        'email': 'hr@optivision-labs.example',
        'company_name': 'OptiVision Labs (Demo Employer)',
        'company_email': 'hiring@optivision-labs.example',
        'company_website': 'https://optivision-labs.example',
        'company_location': 'Pune, India',
        'company_description': 'Fictional demonstration employer focused on Computer Vision, OCR, and Video Analytics.',
        'category': 'Computer Vision',
    },
    {
        'username': 'demo_emp_nlp',
        'email': 'hr@lexicon-genai.example',
        'company_name': 'Lexicon GenAI Studio (Demo Employer)',
        'company_email': 'jobs@lexicon-genai.example',
        'company_website': 'https://lexicon-genai.example',
        'company_location': 'Remote / Chennai, India',
        'company_description': 'Fictional demonstration employer developing NLP, RAG, and Conversational AI solutions.',
        'category': 'NLP and Generative AI',
    },
    {
        'username': 'demo_emp_mlops',
        'email': 'hr@cloudscale-mlops.example',
        'company_name': 'CloudScale MLOps (Demo Employer)',
        'company_email': 'recruit@cloudscale-mlops.example',
        'company_website': 'https://cloudscale-mlops.example',
        'company_location': 'Bengaluru, India',
        'company_description': 'Fictional demonstration employer operating Data Engineering, MLOps, and AI Research teams.',
        'category': 'Data Engineering and MLOps',
    },
]


class Command(BaseCommand):
    """Create 5 fictional demonstration employers and assign existing jobs without duplicating jobs."""

    help = 'Seed 5 fictional demonstration employers and associate unassigned jobs.'

    def handle(self, *args, **options):
        employer_group, _ = Group.objects.get_or_create(name='Employer')
        created_count = 0
        assigned_count = 0

        with transaction.atomic():
            profiles_by_category = {}
            fallback_profile = None

            for idx, emp in enumerate(FICTIONAL_EMPLOYERS):
                user, u_created = User.objects.get_or_create(
                    username=emp['username'],
                    defaults={
                        'email': emp['email'],
                        'is_staff': False,
                        'is_superuser': False,
                        'is_active': True,
                    },
                )
                if u_created:
                    user.set_password('DemoEmployer123!')
                    user.save()
                user.groups.add(employer_group)

                profile, p_created = EmployerProfile.objects.get_or_create(
                    user=user,
                    defaults={
                        'company_name': emp['company_name'],
                        'company_email': emp['company_email'],
                        'company_website': emp['company_website'],
                        'company_location': emp['company_location'],
                        'company_description': emp['company_description'],
                        'approval_status': 'APPROVED',
                    },
                )
                if p_created:
                    created_count += 1
                profiles_by_category[emp['category']] = profile
                if idx == 4:
                    fallback_profile = profile

            # Assign unassigned jobs to matching category employer (or fallback for Research)
            for job in Job.objects.filter(employer__isnull=True):
                target_profile = profiles_by_category.get(job.category, fallback_profile)
                if target_profile:
                    job.employer = target_profile
                    job.location = target_profile.company_location
                    job.save(update_fields=['employer', 'location', 'updated_at'])
                    assigned_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Employer seed complete: {created_count} employers created, '
                f'{assigned_count} jobs assigned. Total Employers: {EmployerProfile.objects.count()}.'
            )
        )
