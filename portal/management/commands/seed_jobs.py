import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from portal.models import Job, JobSkill, Skill


class Command(BaseCommand):
    """Idempotent management command to seed the 30 predefined AI/DS job profiles."""

    help = 'Import predefined job profiles and skills from database/jobs.json.'

    def handle(self, *args, **options):
        json_path = Path(settings.BASE_DIR) / 'database' / 'jobs.json'
        if not json_path.exists():
            raise CommandError(f'Dataset file not found: {json_path}')

        with json_path.open('r', encoding='utf-8') as f:
            jobs_data = json.load(f)

        jobs_created = 0
        jobs_updated = 0
        skills_created = 0
        links_created = 0

        with transaction.atomic():
            for entry in jobs_data:
                job, created = Job.objects.get_or_create(
                    title=entry['title'],
                    defaults={
                        'category': entry['category'],
                        'description': entry['description'],
                        'experience_level': entry['experience_level'],
                        'is_active': True,
                    },
                )
                if created:
                    jobs_created += 1
                else:
                    # Update metadata without touching unrelated admin-created jobs
                    job.category = entry['category']
                    job.description = entry['description']
                    job.experience_level = entry['experience_level']
                    job.save(update_fields=['category', 'description', 'experience_level', 'updated_at'])
                    jobs_updated += 1

                for skill_name in entry['skills']:
                    skill, s_created = Skill.objects.get_or_create(name=skill_name.strip())
                    if s_created:
                        skills_created += 1

                    _, link_created = JobSkill.objects.get_or_create(job=job, skill=skill)
                    if link_created:
                        links_created += 1

        self.stdout.write(
            self.style.SUCCESS(
                f'Seed completed: {jobs_created} jobs created, {jobs_updated} jobs updated, '
                f'{skills_created} skills created, {links_created} job-skill links created. '
                f'Totals in DB -> Jobs: {Job.objects.count()}, Skills: {Skill.objects.count()}.'
            )
        )
