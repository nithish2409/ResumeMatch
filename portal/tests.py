import shutil
import tempfile
from io import StringIO

from datetime import timedelta
from io import BytesIO, StringIO
from unittest.mock import patch
from PIL import Image

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from portal.forms import JobForm
from portal.job_matcher import generate_recommendations_for_resume, get_recommendation_level
from portal.models import (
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
from portal.resume_parser import extract_skills_from_text

User = get_user_model()


class Phase1FrontendTests(TestCase):
    """Verify core pages, navigation links, and static asset references."""

    def test_home_page(self):
        response = self.client.get(reverse('portal:home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'ResumeMatch')
        self.assertContains(response, 'How the System Works')
        self.assertContains(response, 'workflow-illustration.svg')
        self.assertContains(response, 'style.css')
        self.assertContains(response, 'script.js')

    def test_explore_jobs_page(self):
        call_command('seed_jobs', stdout=StringIO())
        response = self.client.get(reverse('portal:explore_jobs'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Explore AI &amp; Data Science Job Profiles')
        self.assertContains(response, 'jobSearch')
        self.assertContains(response, 'categoryFilter')
        self.assertContains(response, 'experienceFilter')
        self.assertContains(response, 'Data Scientist')

    def test_public_auth_pages_return_200(self):
        for route_name in ['portal:login', 'portal:signup']:
            response = self.client.get(reverse(route_name))
            self.assertEqual(response.status_code, 200)

    def test_protected_pages_require_authentication(self):
        for route_name in ['portal:analyze', 'portal:dashboard', 'portal:results', 'portal:history']:
            response = self.client.get(reverse(route_name))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse('portal:login'), response.url)


class Phase2DatabaseAndSeedTests(TestCase):
    """Verify database models, integrity constraints, and idempotent seed_jobs command."""

    def test_seed_jobs_creates_30_jobs_and_is_idempotent(self):
        out = StringIO()
        call_command('seed_jobs', stdout=out)
        self.assertEqual(Job.objects.count(), 30)
        self.assertGreater(Skill.objects.count(), 0)

        for job in Job.objects.all():
            self.assertGreater(job.job_skills.count(), 0, f'{job.title} has no skills')

        skill_count_before = Skill.objects.count()
        link_count_before = JobSkill.objects.count()
        call_command('seed_jobs', stdout=out)
        self.assertEqual(Job.objects.count(), 30)
        self.assertEqual(Skill.objects.count(), skill_count_before)
        self.assertEqual(JobSkill.objects.count(), link_count_before)

    def test_seed_jobs_preserves_admin_created_jobs(self):
        Job.objects.create(
            title='Custom Admin AI Role',
            category='Research and Emerging AI',
            description='Admin-created custom profile.',
            experience_level='Senior Level',
        )
        call_command('seed_jobs', stdout=StringIO())
        self.assertEqual(Job.objects.count(), 31)
        self.assertTrue(Job.objects.filter(title='Custom Admin AI Role').exists())

    def test_unique_skill_and_composite_job_skill_constraints(self):
        skill = Skill.objects.create(name='Python')
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Skill.objects.create(name='Python')

        job = Job.objects.create(
            title='Test ML Role',
            category='Artificial Intelligence and Machine Learning',
            description='Test description',
        )
        JobSkill.objects.create(job=job, skill=skill)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                JobSkill.objects.create(job=job, skill=skill)

    def test_resume_skill_and_recommendation_constraints(self):
        user = User.objects.create_user(username='student1', password='Password123!')
        skill = Skill.objects.create(name='SQL')
        job = Job.objects.create(
            title='Test Data Role',
            category='Data Science and Analytics',
            description='Test description',
        )
        resume = Resume.objects.create(
            user=user,
            file='resumes/sample.pdf',
            original_filename='sample.pdf',
        )

        ResumeSkill.objects.create(resume=resume, skill=skill)
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ResumeSkill.objects.create(resume=resume, skill=skill)

        rec = Recommendation.objects.create(
            resume=resume,
            job=job,
            match_score=80.0,
            matched_skills=['SQL'],
            missing_skills=[],
        )
        self.assertEqual(rec.match_score, 80.0)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Recommendation.objects.create(resume=resume, job=job, match_score=50.0)

        job2 = Job.objects.create(
            title='Test Data Role 2',
            category='Data Science and Analytics',
            description='Test description 2',
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Recommendation.objects.create(resume=resume, job=job2, match_score=105.0)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Recommendation.objects.create(resume=resume, job=job2, match_score=-5.0)


class Phase3ViewsAndAdminTests(TestCase):
    """Verify database-driven views, ORM filtering/sorting, JobForm validation, and Admin CRUD."""

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())

    def test_explore_jobs_displays_all_30_and_filters_correctly(self):
        resp_all = self.client.get(reverse('portal:explore_jobs'))
        self.assertEqual(resp_all.status_code, 200)
        self.assertEqual(resp_all.context['paginator'].count, 30)
        self.assertEqual(len(resp_all.context['jobs']), 10)

        resp_cat = self.client.get(reverse('portal:explore_jobs'), {'category': 'Computer Vision'})
        self.assertEqual(resp_cat.status_code, 200)
        self.assertEqual(resp_cat.context['paginator'].count, 5)

        resp_search = self.client.get(reverse('portal:explore_jobs'), {'q': 'Tesseract'})
        self.assertEqual(resp_search.status_code, 200)
        self.assertContains(resp_search, 'OCR Engineer')

        resp_exp = self.client.get(reverse('portal:explore_jobs'), {'experience': 'Entry Level'})
        self.assertEqual(resp_exp.status_code, 200)
        for job in resp_exp.context['jobs']:
            self.assertEqual(job.experience_level, 'Entry Level')

        resp_sort = self.client.get(reverse('portal:explore_jobs'), {'sort': 'title_desc'})
        titles = [j.title for j in resp_sort.context['jobs']]
        self.assertEqual(titles, sorted(titles, reverse=True))

    def test_job_detail_view_displays_job_and_skills(self):
        job = Job.objects.get(title='Data Scientist')
        resp = self.client.get(reverse('portal:job_detail', kwargs={'pk': job.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'Data Scientist')
        self.assertContains(resp, 'Python')
        self.assertContains(resp, 'Machine Learning')

    def test_job_form_validation(self):
        invalid_form = JobForm(data={
            'title': 'data scientist',
            'category': 'Data Science and Analytics',
            'experience_level': 'Mid Level',
            'description': 'Short',
            'is_active': True,
        })
        self.assertFalse(invalid_form.is_valid())
        self.assertIn('title', invalid_form.errors)
        self.assertIn('description', invalid_form.errors)

        valid_form = JobForm(data={
            'title': 'Applied NLP Researcher',
            'category': 'NLP and Generative AI',
            'experience_level': 'Senior Level',
            'description': 'Research and evaluate transformer language models.',
            'is_active': True,
        })
        self.assertTrue(valid_form.is_valid())

    def test_admin_access_control_and_crud(self):
        anon_resp = self.client.get('/admin/portal/job/')
        self.assertEqual(anon_resp.status_code, 302)

        regular_user = User.objects.create_user(username='regular', password='Password123!')
        self.client.force_login(regular_user)
        non_staff_resp = self.client.get('/admin/portal/job/')
        self.assertEqual(non_staff_resp.status_code, 302)

        admin_user = User.objects.create_superuser(username='admin', email='admin@example.com', password='AdminPassword123!')
        self.client.force_login(admin_user)

        list_resp = self.client.get('/admin/portal/job/')
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'Data Scientist')

        create_resp = self.client.post('/admin/portal/job/add/', {
            'title': 'Admin Created Role',
            'category': 'Research and Emerging AI',
            'experience_level': 'Mid Level',
            'description': 'Created through Django Admin CRUD test.',
            'is_active': 'on',
            'job_skills-TOTAL_FORMS': '0',
            'job_skills-INITIAL_FORMS': '0',
            'job_skills-MIN_NUM_FORMS': '0',
            'job_skills-MAX_NUM_FORMS': '1000',
        })
        self.assertEqual(create_resp.status_code, 302)
        created_job = Job.objects.get(title='Admin Created Role')

        update_resp = self.client.post(f'/admin/portal/job/{created_job.pk}/change/', {
            'title': 'Admin Updated Role',
            'category': 'Research and Emerging AI',
            'experience_level': 'Senior Level',
            'description': 'Updated through Django Admin CRUD test.',
            'is_active': 'on',
            'job_skills-TOTAL_FORMS': '0',
            'job_skills-INITIAL_FORMS': '0',
            'job_skills-MIN_NUM_FORMS': '0',
            'job_skills-MAX_NUM_FORMS': '1000',
        })
        self.assertEqual(update_resp.status_code, 302)
        created_job.refresh_from_db()
        self.assertEqual(created_job.title, 'Admin Updated Role')

        delete_resp = self.client.post(f'/admin/portal/job/{created_job.pk}/delete/', {'post': 'yes'})
        self.assertEqual(delete_resp.status_code, 302)
        self.assertFalse(Job.objects.filter(pk=created_job.pk).exists())


class Phase4AuthSessionCookieTests(TestCase):
    """Verify authentication, RBAC, session tracking, and cookie preferences."""

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())

    def test_successful_registration_hashes_password_and_assigns_job_seeker(self):
        resp = self.client.post(reverse('portal:signup'), {
            'username': 'seeker1',
            'email': 'seeker1@example.com',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
            'is_staff': 'on',  # attempt privilege escalation
            'is_superuser': 'on',
        })
        self.assertRedirects(resp, reverse('portal:dashboard'))
        user = User.objects.get(username='seeker1')
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.groups.filter(name='Job Seeker').exists())
        self.assertNotEqual(user.password, 'StrongPass123!')
        self.assertTrue(user.check_password('StrongPass123!'))

    def test_duplicate_username_and_invalid_registration(self):
        User.objects.create_user(username='existing', email='existing@example.com', password='Password123!')

        dup_resp = self.client.post(reverse('portal:signup'), {
            'username': 'existing',
            'email': 'new@example.com',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertEqual(dup_resp.status_code, 200)
        self.assertFormError(dup_resp.context['form'], 'username', 'A user with that username already exists.')

        mismatch_resp = self.client.post(reverse('portal:signup'), {
            'username': 'newuser',
            'email': 'newuser@example.com',
            'password1': 'StrongPass123!',
            'password2': 'DifferentPass123!',
        })
        self.assertEqual(mismatch_resp.status_code, 200)
        self.assertTrue(mismatch_resp.context['form'].errors)

    def test_login_invalid_login_and_post_logout(self):
        User.objects.create_user(username='alice', email='alice@example.com', password='Password123!')

        bad_resp = self.client.post(reverse('portal:login'), {
            'username': 'alice',
            'password': 'WrongPassword!',
        })
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, 'Invalid username or password')

        ok_resp = self.client.post(reverse('portal:login'), {
            'username': 'alice',
            'password': 'Password123!',
        })
        self.assertRedirects(ok_resp, reverse('portal:dashboard'))

        # GET logout is rejected (405 Method Not Allowed)
        get_logout = self.client.get(reverse('portal:logout'))
        self.assertEqual(get_logout.status_code, 405)

        # POST logout succeeds
        post_logout = self.client.post(reverse('portal:logout'))
        self.assertRedirects(post_logout, reverse('portal:home'))
        dash_after_logout = self.client.get(reverse('portal:dashboard'))
        self.assertEqual(dash_after_logout.status_code, 302)

    def test_history_is_scoped_to_logged_in_user(self):
        user_a = User.objects.create_user(username='user_a', password='Password123!')
        user_b = User.objects.create_user(username='user_b', password='Password123!')
        Resume.objects.create(user=user_a, file='resumes/a.pdf', original_filename='resume_a.pdf')
        Resume.objects.create(user=user_b, file='resumes/b.pdf', original_filename='resume_b.pdf')

        self.client.force_login(user_a)
        resp = self.client.get(reverse('portal:history'))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'resume_a.pdf')
        self.assertNotContains(resp, 'resume_b.pdf')

    def test_session_persistence_across_requests(self):
        user = User.objects.create_user(username='session_user', password='Password123!')
        self.client.force_login(user)

        self.client.get(reverse('portal:explore_jobs'), {'q': 'PyTorch', 'category': 'Computer Vision'})
        self.client.get(reverse('portal:explore_jobs'))

        session = self.client.session
        self.assertEqual(session['last_searched_keyword'], 'PyTorch')
        self.assertEqual(session['last_selected_category'], 'Computer Vision')
        self.assertEqual(session['jobs_browse_count'], 2)

        dash_resp = self.client.get(reverse('portal:dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertContains(dash_resp, 'PyTorch')
        self.assertContains(dash_resp, 'Computer Vision')
        self.assertIn('last_analyzed_resume_id', self.client.session)
        self.assertIn('session_analysis_count', self.client.session)

    def test_cookie_preferences_save_and_reset(self):
        user = User.objects.create_user(username='cookie_user', password='Password123!')
        self.client.force_login(user)

        save_resp = self.client.post(reverse('portal:update_preferences'), {
            'action': 'save',
            'theme': 'dark',
            'preferred_category': 'NLP and Generative AI',
        })
        self.assertRedirects(save_resp, reverse('portal:dashboard'))
        self.assertEqual(self.client.cookies['theme'].value, 'dark')
        self.assertEqual(self.client.cookies['preferred_category'].value, 'NLP and Generative AI')

        dash_resp = self.client.get(reverse('portal:dashboard'))
        self.assertContains(dash_resp, 'data-theme="dark"')

        reset_resp = self.client.post(reverse('portal:update_preferences'), {
            'action': 'reset',
        })
        self.assertRedirects(reset_resp, reverse('portal:dashboard'))
        self.assertEqual(self.client.cookies['theme'].value, '')
        self.assertEqual(self.client.cookies['preferred_category'].value, '')


def _build_synthetic_pdf(text=''):
    """Build a minimal valid PDF byte string containing the given ASCII text."""
    escaped = text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    stream_content = f'BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET' if text else ''
    stream_bytes = stream_content.encode('latin-1')

    objects = [
        b'1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n',
        b'2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n',
        (
            b'3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
            b'/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n'
        ),
        (
            f'4 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n'.encode('latin-1')
            + stream_bytes
            + b'\nendstream\nendobj\n'
        ),
        b'5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n',
    ]

    pdf = bytearray(b'%PDF-1.4\n')
    offsets = []
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode('latin-1'))
    for off in offsets:
        pdf.extend(f'{off:010d} 00000 n \n'.encode('latin-1'))

    pdf.extend(
        f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n'.encode('latin-1')
    )
    return bytes(pdf)


class Phase5ResumeAnalysisTests(TestCase):
    """Verify PDF upload validation, pypdf extraction, skill matching, download/delete RBAC, and sessions."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.temp_media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())

    def setUp(self):
        self.user = User.objects.create_user(username='candidate1', password='Password123!')
        self.other_user = User.objects.create_user(username='candidate2', password='Password123!')
        self.client.force_login(self.user)

    def test_valid_pdf_upload_extraction_and_session_update(self):
        pdf_bytes = _build_synthetic_pdf(
            'Skills: python, sql, ML, NLP, sklearn, Postgres, RESTful API, Git.'
        )
        uploaded = SimpleUploadedFile('my_resume.pdf', pdf_bytes, content_type='application/pdf')

        resp = self.client.post(reverse('portal:analyze'), {'file': uploaded}, follow=True)
        self.assertEqual(resp.status_code, 200)

        resume = Resume.objects.get(user=self.user)
        self.assertEqual(resume.original_filename, 'my_resume.pdf')
        self.assertEqual(resume.analysis_status, 'COMPLETED')
        self.assertNotEqual(resume.file.name, 'resumes/my_resume.pdf')  # safe UUID filename

        skill_names = set(resume.skills.values_list('name', flat=True))
        self.assertTrue({
            'Python', 'SQL', 'Machine Learning', 'NLP',
            'Scikit-learn', 'PostgreSQL', 'REST API', 'Git',
        }.issubset(skill_names))

        # Session keys updated
        self.assertEqual(self.client.session['last_analyzed_resume_id'], resume.id)
        self.assertEqual(self.client.session['session_analysis_count'], 1)

    def test_invalid_extension_oversized_and_corrupted_pdf_rejected(self):
        # 1. Invalid extension
        txt_file = SimpleUploadedFile('resume.txt', b'%PDF-1.4 fake', content_type='text/plain')
        resp_ext = self.client.post(reverse('portal:analyze'), {'file': txt_file})
        self.assertEqual(resp_ext.status_code, 200)
        self.assertContains(resp_ext, 'Only PDF (.pdf) files are supported.')
        self.assertEqual(Resume.objects.count(), 0)

        # 2. Oversized (> 5 MB)
        big_file = SimpleUploadedFile('big.pdf', b'%PDF-1.4 ' + b'0' * (5 * 1024 * 1024 + 10), content_type='application/pdf')
        resp_big = self.client.post(reverse('portal:analyze'), {'file': big_file})
        self.assertEqual(resp_big.status_code, 200)
        self.assertContains(resp_big, 'File size exceeds the 5 MB limit.')
        self.assertEqual(Resume.objects.count(), 0)

        # 3. Corrupted PDF
        corrupt_file = SimpleUploadedFile('corrupt.pdf', b'%PDF-1.4 corrupted-garbage', content_type='application/pdf')
        resp_corrupt = self.client.post(reverse('portal:analyze'), {'file': corrupt_file})
        self.assertEqual(resp_corrupt.status_code, 200)
        self.assertContains(resp_corrupt, 'corrupted or unreadable')
        self.assertEqual(Resume.objects.count(), 0)

    def test_pdf_without_extractable_text_handled_gracefully(self):
        empty_text_pdf = _build_synthetic_pdf('')
        uploaded = SimpleUploadedFile('scanned.pdf', empty_text_pdf, content_type='application/pdf')
        resp = self.client.post(reverse('portal:analyze'), {'file': uploaded}, follow=True)
        self.assertEqual(resp.status_code, 200)

        resume = Resume.objects.get(user=self.user)
        self.assertEqual(resume.analysis_status, 'FAILED')
        self.assertEqual(resume.skills.count(), 0)
        self.assertContains(resp, 'does not contain extractable text')
        self.assertEqual(self.client.session.get('session_analysis_count', 0), 0)

    def test_skill_extraction_aliases_dedup_and_no_partial_word_false_positives(self):
        text = 'Built React, JavaScript, and Digital GitHub HTML pages. Experienced in python, PYTHON, and LLM.'
        skills = extract_skills_from_text(text, ['R', 'Java', 'Git', 'Python', 'LLM', 'Machine Learning'])
        self.assertEqual(skills, ['LLM', 'Python'])
        self.assertNotIn('R', skills)
        self.assertNotIn('Java', skills)
        self.assertNotIn('Git', skills)
        self.assertNotIn('Machine Learning', skills)

    def test_authorized_and_unauthorized_download_and_delete(self):
        pdf_bytes = _build_synthetic_pdf('Python and SQL developer')
        uploaded = SimpleUploadedFile('private_cv.pdf', pdf_bytes, content_type='application/pdf')
        self.client.post(reverse('portal:analyze'), {'file': uploaded})
        resume = Resume.objects.get(user=self.user)
        stored_name = resume.file.name

        # Owner can download
        dl_resp = self.client.get(reverse('portal:download_resume', kwargs={'pk': resume.pk}))
        self.assertEqual(dl_resp.status_code, 200)
        self.assertIn('private_cv.pdf', dl_resp['Content-Disposition'])
        dl_resp.close()

        # Public media URL is NOT exposed
        media_resp = self.client.get(f'/media/{stored_name}')
        self.assertEqual(media_resp.status_code, 404)

        # Another user cannot download or delete
        self.client.force_login(self.other_user)
        other_dl = self.client.get(reverse('portal:download_resume', kwargs={'pk': resume.pk}))
        self.assertEqual(other_dl.status_code, 404)
        other_del = self.client.post(reverse('portal:delete_resume', kwargs={'pk': resume.pk}))
        self.assertEqual(other_del.status_code, 404)
        self.assertTrue(Resume.objects.filter(pk=resume.pk).exists())

        # Owner can delete and stored file is removed
        self.client.force_login(self.user)
        del_resp = self.client.post(reverse('portal:delete_resume', kwargs={'pk': resume.pk}))
        self.assertRedirects(del_resp, reverse('portal:history'))
        self.assertFalse(Resume.objects.filter(pk=resume.pk).exists())
        self.assertFalse(resume.file.storage.exists(stored_name))


class Phase6RecommendationTests(TestCase):
    """Verify content-based recommendation scoring, ranking, edge cases, and end-to-end flow."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.temp_media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())

    def setUp(self):
        self.user = User.objects.create_user(username='rec_user', password='Password123!')
        self.other_user = User.objects.create_user(username='other_rec_user', password='Password123!')

    def _create_resume_with_skills(self, user, skill_names, filename='cv.pdf'):
        resume = Resume.objects.create(
            user=user,
            file=SimpleUploadedFile(filename, _build_synthetic_pdf(' '.join(skill_names))),
            original_filename=filename,
            extracted_text=' '.join(skill_names),
            analysis_status='COMPLETED',
        )
        for name in skill_names:
            skill, _ = Skill.objects.get_or_create(name=name)
            ResumeSkill.objects.get_or_create(resume=resume, skill=skill)
        return resume

    def test_computer_vision_engineer_80_percent_example_and_levels(self):
        resume = self._create_resume_with_skills(
            self.user,
            ['Python', 'SQL', 'OpenCV', 'PyTorch', 'YOLO'],
        )
        recs = generate_recommendations_for_resume(resume)
        self.assertLessEqual(len(recs), 5)

        cv_rec = next(r for r in recs if r.job.title == 'Computer Vision Engineer')
        self.assertEqual(cv_rec.match_score, 80.0)
        self.assertEqual(cv_rec.matched_skills, ['OpenCV', 'PyTorch', 'Python', 'YOLO'])
        self.assertEqual(cv_rec.missing_skills, ['CNN'])
        self.assertEqual(get_recommendation_level(cv_rec.match_score), 'Highly recommended')

        # Check threshold boundaries without gaps
        self.assertEqual(get_recommendation_level(100.0), 'Highly recommended')
        self.assertEqual(get_recommendation_level(79.9), 'Recommended')
        self.assertEqual(get_recommendation_level(60.0), 'Recommended')
        self.assertEqual(get_recommendation_level(59.9), 'Moderate match')
        self.assertEqual(get_recommendation_level(40.0), 'Moderate match')
        self.assertEqual(get_recommendation_level(39.9), 'Low match')
        self.assertEqual(get_recommendation_level(0.1), 'Low match')
        self.assertEqual(get_recommendation_level(0.0), 'No match')

    def test_complete_match_empty_skills_zero_match_and_no_skill_job(self):
        # Job without required skills must not cause ZeroDivisionError
        Job.objects.create(
            title='Empty Skill Job',
            category='Research and Emerging AI',
            description='No skills defined.',
            is_active=True,
        )

        # Complete match (100%)
        full_resume = self._create_resume_with_skills(
            self.user,
            ['Python', 'SQL', 'Statistics', 'Machine Learning', 'Pandas'],
            filename='full.pdf',
        )
        full_recs = generate_recommendations_for_resume(full_resume)
        self.assertEqual(full_recs[0].job.title, 'Data Scientist')
        self.assertEqual(full_recs[0].match_score, 100.0)
        self.assertEqual(full_recs[0].missing_skills, [])

        # Empty resume skills -> 0 recommendations
        empty_resume = self._create_resume_with_skills(self.user, [], filename='empty.pdf')
        self.assertEqual(generate_recommendations_for_resume(empty_resume), [])

        # Zero skill match -> 0 recommendations
        unmatched_resume = self._create_resume_with_skills(self.user, ['COBOL'], filename='cobol.pdf')
        self.assertEqual(generate_recommendations_for_resume(unmatched_resume), [])

    def test_ranking_tie_breaking_max_five_inactive_exclusion_and_no_duplicates(self):
        # Create an inactive job that would otherwise match 100%
        inactive_job = Job.objects.create(
            title='Inactive Python Role',
            category='Data Science and Analytics',
            description='Inactive role.',
            is_active=False,
        )
        py_skill = Skill.objects.get(name='Python')
        JobSkill.objects.create(job=inactive_job, skill=py_skill)

        # Create two active jobs with identical 100% score and 1 matched skill to test deterministic job.id tie-break
        job_a = Job.objects.create(
            title='Tie Break Job A',
            category='Research and Emerging AI',
            description='Tie break A.',
            is_active=True,
        )
        job_b = Job.objects.create(
            title='Tie Break Job B',
            category='Research and Emerging AI',
            description='Tie break B.',
            is_active=True,
        )
        unique_skill, _ = Skill.objects.get_or_create(name='QuantumML')
        JobSkill.objects.create(job=job_a, skill=unique_skill)
        JobSkill.objects.create(job=job_b, skill=unique_skill)

        tie_resume = self._create_resume_with_skills(self.user, ['QuantumML'], filename='tie.pdf')
        tie_recs = generate_recommendations_for_resume(tie_resume)
        self.assertEqual([r.job_id for r in tie_recs], [job_a.id, job_b.id])

        # Re-running does not create duplicate Recommendation rows
        generate_recommendations_for_resume(tie_resume)
        self.assertEqual(Recommendation.objects.filter(resume=tie_resume).count(), 2)

        # Broad resume matches >5 jobs -> capped at 5 and excludes inactive_job
        broad_resume = self._create_resume_with_skills(self.user, ['Python'], filename='broad.pdf')
        broad_recs = generate_recommendations_for_resume(broad_resume)
        self.assertEqual(len(broad_recs), 5)
        self.assertNotIn(inactive_job.id, [r.job_id for r in broad_recs])

    def test_end_to_end_upload_to_results_and_ownership_protection(self):
        self.client.force_login(self.user)
        pdf_bytes = _build_synthetic_pdf('Experienced in Python, SQL, OpenCV, PyTorch, and YOLO.')
        uploaded = SimpleUploadedFile('cv_engineer.pdf', pdf_bytes, content_type='application/pdf')

        resp = self.client.post(reverse('portal:analyze'), {'file': uploaded}, follow=True)
        self.assertEqual(resp.status_code, 200)
        resume = Resume.objects.get(user=self.user)
        self.assertRedirects(
            self.client.post(reverse('portal:analyze'), {
                'file': SimpleUploadedFile('cv2.pdf', pdf_bytes, content_type='application/pdf'),
            }),
            reverse('portal:resume_results', kwargs={'pk': resume.id + 1}),
        )

        self.assertContains(resp, 'Computer Vision Engineer')
        self.assertContains(resp, '80% Match')
        self.assertContains(resp, 'Highly recommended')
        self.assertContains(resp, 'CNN')

        # Another user cannot view this resume's recommendations
        self.client.force_login(self.other_user)
        unauth_resp = self.client.get(reverse('portal:resume_results', kwargs={'pk': resume.pk}))
        self.assertEqual(unauth_resp.status_code, 404)


class Phase7DashboardPaginationAjaxTests(TestCase):
    """Verify real ORM dashboard stats, pagination (10/5), and Fetch JSON API."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.temp_media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())

    def setUp(self):
        self.user = User.objects.create_user(username='dash_user', password='Password123!')

    def test_dashboard_real_orm_statistics(self):
        self.client.force_login(self.user)
        pdf_bytes = _build_synthetic_pdf('Python, SQL, OpenCV, PyTorch, YOLO')
        self.client.post(reverse('portal:analyze'), {
            'file': SimpleUploadedFile('cv_stats.pdf', pdf_bytes, content_type='application/pdf'),
        })

        resp = self.client.get(reverse('portal:dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context['total_resumes'], 1)
        self.assertEqual(resp.context['completed_analyses'], 1)
        self.assertEqual(resp.context['highest_match_score'], 80.0)
        self.assertContains(resp, 'cv_stats.pdf')
        self.assertContains(resp, 'Computer Vision Engineer')
        self.assertContains(resp, '80%')

    def test_explore_jobs_pagination_and_ajax_api(self):
        # Page 2 of 30 active jobs (10 per page)
        page2_resp = self.client.get(reverse('portal:explore_jobs'), {'page': 2, 'sort': 'category_asc'})
        self.assertEqual(page2_resp.status_code, 200)
        self.assertEqual(page2_resp.context['page_obj'].number, 2)
        self.assertEqual(len(page2_resp.context['jobs']), 10)

        # AJAX JSON API returns valid paginated payload
        api_resp = self.client.get(reverse('portal:jobs_api'), {'q': 'Python', 'page': 1, 'sort': 'title_asc'})
        self.assertEqual(api_resp.status_code, 200)
        payload = api_resp.json()
        self.assertEqual(payload['page'], 1)
        self.assertEqual(len(payload['jobs']), 10)
        self.assertGreater(payload['total_matching'], 10)
        self.assertTrue(payload['has_next'])

        # Invalid sort returns 400
        bad_api = self.client.get(reverse('portal:jobs_api'), {'sort': 'invalid_sort'})
        self.assertEqual(bad_api.status_code, 400)

    def test_history_pagination_5_per_page(self):
        self.client.force_login(self.user)
        for i in range(7):
            Resume.objects.create(
                user=self.user,
                file=SimpleUploadedFile(f'cv_{i}.pdf', _build_synthetic_pdf('Python')),
                original_filename=f'cv_{i}.pdf',
                analysis_status='COMPLETED',
            )

        page1 = self.client.get(reverse('portal:history'))
        self.assertEqual(page1.status_code, 200)
        self.assertEqual(len(page1.context['resumes']), 5)
        self.assertEqual(page1.context['page_obj'].paginator.num_pages, 2)

        page2 = self.client.get(reverse('portal:history'), {'page': 2})
        self.assertEqual(page2.status_code, 200)
        self.assertEqual(len(page2.context['resumes']), 2)


class Phase8EndToEndWorkflowTest(TestCase):
    """Verify the complete 16-step user and administrator workflow end-to-end."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.temp_media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())

    def test_complete_16_step_workflow(self):
        # 1. Register a user (signup logs the user in)
        signup_resp = self.client.post(reverse('portal:signup'), {
            'username': 'e2e_student',
            'email': 'e2e@example.com',
            'password1': 'E2EPassword123!',
            'password2': 'E2EPassword123!',
        })
        self.assertRedirects(signup_resp, reverse('portal:dashboard'))

        # Logout and 2. Log in explicitly
        self.client.post(reverse('portal:logout'))
        login_resp = self.client.post(reverse('portal:login'), {
            'username': 'e2e_student',
            'password': 'E2EPassword123!',
        })
        self.assertRedirects(login_resp, reverse('portal:dashboard'))

        # 3. Browse the 30 job profiles (with search & category for session verification)
        jobs_resp = self.client.get(reverse('portal:explore_jobs'), {
            'q': 'Python',
            'category': 'Computer Vision',
        })
        self.assertEqual(jobs_resp.status_code, 200)
        self.assertEqual(jobs_resp.context['total_active_jobs'], 30)

        # 4-8. Upload synthetic PDF -> extract text -> identify skills -> score -> display top 5
        pdf_bytes = _build_synthetic_pdf('Skills: Python, OpenCV, PyTorch, YOLO, SQL')
        analyze_resp = self.client.post(
            reverse('portal:analyze'),
            {'file': SimpleUploadedFile('e2e_cv.pdf', pdf_bytes, content_type='application/pdf')},
            follow=True,
        )
        self.assertEqual(analyze_resp.status_code, 200)
        self.assertContains(analyze_resp, 'Computer Vision Engineer')
        self.assertContains(analyze_resp, '80% Match')
        resume = Resume.objects.get(user__username='e2e_student')

        # 9. View analysis history
        hist_resp = self.client.get(reverse('portal:history'))
        self.assertEqual(hist_resp.status_code, 200)
        self.assertContains(hist_resp, 'e2e_cv.pdf')

        # 10. Download the uploaded resume
        dl_resp = self.client.get(reverse('portal:download_resume', kwargs={'pk': resume.pk}))
        self.assertEqual(dl_resp.status_code, 200)
        dl_resp.close()

        # 11. Delete the resume
        del_resp = self.client.post(reverse('portal:delete_resume', kwargs={'pk': resume.pk}))
        self.assertRedirects(del_resp, reverse('portal:history'))
        self.assertFalse(Resume.objects.filter(pk=resume.pk).exists())

        # 12. Change cookie preferences
        pref_resp = self.client.post(reverse('portal:update_preferences'), {
            'action': 'save',
            'theme': 'dark',
            'preferred_category': 'NLP and Generative AI',
        })
        self.assertRedirects(pref_resp, reverse('portal:dashboard'))
        self.assertEqual(self.client.cookies['theme'].value, 'dark')

        # 13. Verify session information
        session = self.client.session
        self.assertEqual(session['last_searched_keyword'], 'Python')
        self.assertEqual(session['last_selected_category'], 'Computer Vision')
        self.assertEqual(session['session_analysis_count'], 1)

        # Verify normal user cannot access Django Admin
        self.assertEqual(self.client.get('/admin/portal/job/').status_code, 302)

        # 14. Log out
        self.client.post(reverse('portal:logout'))

        # 15. Log in as administrator & 16. Perform job CRUD operations
        admin_user = User.objects.create_superuser(
            username='e2e_admin',
            email='admin@example.com',
            password='AdminPass123!',
        )
        self.client.force_login(admin_user)
        add_resp = self.client.post('/admin/portal/job/add/', {
            'title': 'E2E Admin Job',
            'category': 'Research and Emerging AI',
            'experience_level': 'Mid Level',
            'description': 'Created in E2E admin CRUD verification.',
            'is_active': 'on',
            'job_skills-TOTAL_FORMS': '0',
            'job_skills-INITIAL_FORMS': '0',
            'job_skills-MIN_NUM_FORMS': '0',
            'job_skills-MAX_NUM_FORMS': '1000',
        })
        self.assertEqual(add_resp.status_code, 302)
        created_job = Job.objects.get(title='E2E Admin Job')
        del_job_resp = self.client.post(f'/admin/portal/job/{created_job.pk}/delete/', {'post': 'yes'})
        self.assertEqual(del_job_resp.status_code, 302)
        self.assertFalse(Job.objects.filter(pk=created_job.pk).exists())


class RoleBasedAdminModuleTests(TestCase):
    """Verify role-based login redirection, custom Admin CRUD, RBAC 403s, analytics, and CSV exports."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.temp_media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())

    def setUp(self):
        self.admin_user = User.objects.create_user(
            username='portal_admin',
            email='portal_admin@example.com',
            password='AdminPassword123!',
            is_staff=True,
        )
        self.normal_user = User.objects.create_user(
            username='normal_seeker',
            email='seeker@example.com',
            password='UserPassword123!',
            is_staff=False,
        )

    def test_role_based_login_redirect_and_unauthorized_admin_access(self):
        # Admin login redirects to custom admin dashboard
        admin_login = self.client.post(reverse('portal:login'), {
            'username': 'portal_admin',
            'password': 'AdminPassword123!',
        })
        self.assertRedirects(admin_login, reverse('portal:admin_dashboard'))
        self.client.post(reverse('portal:logout'))

        # Normal user login redirects to user dashboard
        user_login = self.client.post(reverse('portal:login'), {
            'username': 'normal_seeker',
            'password': 'UserPassword123!',
        })
        self.assertRedirects(user_login, reverse('portal:dashboard'))

        # Normal user receives 403 Forbidden on all custom admin endpoints
        for route_name in [
            'portal:admin_dashboard',
            'portal:admin_jobs',
            'portal:admin_job_create',
            'portal:admin_skills',
            'portal:admin_skill_create',
            'portal:admin_users',
            'portal:admin_analytics',
            'portal:admin_export',
            'portal:admin_export_csv',
        ]:
            resp = self.client.get(reverse(route_name))
            self.assertEqual(resp.status_code, 403, f'{route_name} did not return 403 for normal user')

        # Anonymous user redirects to login
        self.client.post(reverse('portal:logout'))
        anon_resp = self.client.get(reverse('portal:admin_dashboard'))
        self.assertEqual(anon_resp.status_code, 302)

    def test_admin_job_crud_deletion_protection_and_activation(self):
        self.client.force_login(self.admin_user)
        py_skill = Skill.objects.get(name='Python')
        sql_skill = Skill.objects.get(name='SQL')

        # Validation: empty skills rejected
        bad_create = self.client.post(reverse('portal:admin_job_create'), {
            'title': 'No Skill Job',
            'category': 'Data Science and Analytics',
            'experience_level': 'Mid Level',
            'description': 'Valid description with enough length.',
            'is_active': 'on',
        })
        self.assertEqual(bad_create.status_code, 200)
        self.assertFalse(Job.objects.filter(title='No Skill Job').exists())

        # Create job with Python + SQL
        create_resp = self.client.post(reverse('portal:admin_job_create'), {
            'title': 'Custom Analytics Lead',
            'category': 'Data Science and Analytics',
            'experience_level': 'Senior Level',
            'location': 'Bengaluru',
            'employment_type': 'Full-time',
            'description': 'Lead analytics architecture and SQL modeling.',
            'is_active': 'on',
            'accepts_applications': 'on',
            'skills': [py_skill.id, sql_skill.id],
        })
        self.assertRedirects(create_resp, reverse('portal:admin_jobs'))
        new_job = Job.objects.get(title='Custom Analytics Lead')
        self.assertEqual(new_job.skills.count(), 2)

        # Edit job
        edit_resp = self.client.post(reverse('portal:admin_job_edit', kwargs={'pk': new_job.pk}), {
            'title': 'Custom Analytics Lead Updated',
            'category': 'Data Science and Analytics',
            'experience_level': 'Senior Level',
            'location': 'Bengaluru',
            'employment_type': 'Full-time',
            'description': 'Updated analytics architecture role.',
            'is_active': 'on',
            'accepts_applications': 'on',
            'skills': [py_skill.id],
        })
        self.assertRedirects(edit_resp, reverse('portal:admin_jobs'))
        new_job.refresh_from_db()
        self.assertEqual(new_job.title, 'Custom Analytics Lead Updated')
        self.assertEqual(new_job.skills.count(), 1)

        # Toggle active status (deactivate & reactivate)
        self.client.post(reverse('portal:admin_job_toggle', kwargs={'pk': new_job.pk}))
        new_job.refresh_from_db()
        self.assertFalse(new_job.is_active)
        self.client.post(reverse('portal:admin_job_toggle', kwargs={'pk': new_job.pk}))
        new_job.refresh_from_db()
        self.assertTrue(new_job.is_active)

        # Unreferenced job can be deleted
        del_resp = self.client.post(reverse('portal:admin_job_delete', kwargs={'pk': new_job.pk}))
        self.assertRedirects(del_resp, reverse('portal:admin_jobs'))
        self.assertFalse(Job.objects.filter(pk=new_job.pk).exists())

        # Referenced job is protected from deletion
        resume = Resume.objects.create(
            user=self.normal_user,
            file=SimpleUploadedFile('ref.pdf', _build_synthetic_pdf('Python')),
            original_filename='ref.pdf',
            analysis_status='COMPLETED',
        )
        ds_job = Job.objects.get(title='Data Scientist')
        Recommendation.objects.create(
            resume=resume,
            job=ds_job,
            match_score=20.0,
            matched_skills=['Python'],
            missing_skills=['SQL', 'Statistics', 'Machine Learning', 'Pandas'],
        )
        prot_resp = self.client.post(reverse('portal:admin_job_delete', kwargs={'pk': ds_job.pk}))
        self.assertRedirects(prot_resp, reverse('portal:admin_jobs'))
        self.assertTrue(Job.objects.filter(pk=ds_job.pk).exists())

    def test_admin_skill_crud_and_new_skill_recognition_in_analysis(self):
        self.client.force_login(self.admin_user)

        # Duplicate skill prevented (case-insensitive)
        dup_resp = self.client.post(reverse('portal:admin_skill_create'), {'name': 'python'})
        self.assertEqual(dup_resp.status_code, 200)
        self.assertContains(dup_resp, 'already exists')

        # Create new skill 'dbt'
        add_resp = self.client.post(reverse('portal:admin_skill_create'), {'name': 'dbt'})
        self.assertRedirects(add_resp, reverse('portal:admin_skills'))
        dbt_skill = Skill.objects.get(name='dbt')

        # Edit skill to 'dbt Core'
        edit_resp = self.client.post(reverse('portal:admin_skill_edit', kwargs={'pk': dbt_skill.pk}), {'name': 'dbt Core'})
        self.assertRedirects(edit_resp, reverse('portal:admin_skills'))
        dbt_skill.refresh_from_db()
        self.assertEqual(dbt_skill.name, 'dbt Core')

        # Create a new job requiring 'dbt Core'
        self.client.post(reverse('portal:admin_job_create'), {
            'title': 'Analytics Engineer (dbt)',
            'category': 'Data Engineering and MLOps',
            'experience_level': 'Mid Level',
            'location': 'Remote',
            'employment_type': 'Full-time',
            'description': 'Build modular SQL transformations using dbt Core.',
            'is_active': 'on',
            'accepts_applications': 'on',
            'skills': [dbt_skill.id],
        })

        # Normal user uploads resume mentioning 'dbt Core' -> recognized and matched 100%!
        self.client.force_login(self.normal_user)
        pdf_bytes = _build_synthetic_pdf('Experienced in dbt Core data modeling.')
        analyze_resp = self.client.post(
            reverse('portal:analyze'),
            {'file': SimpleUploadedFile('dbt_cv.pdf', pdf_bytes, content_type='application/pdf')},
            follow=True,
        )
        self.assertEqual(analyze_resp.status_code, 200)
        self.assertContains(analyze_resp, 'dbt Core')
        self.assertContains(analyze_resp, 'Analytics Engineer (dbt)')
        self.assertContains(analyze_resp, '100% Match')

        # Historical recommendation is preserved even if job requirements are later edited
        resume = Resume.objects.get(user=self.normal_user)
        rec = Recommendation.objects.get(resume=resume, job__title='Analytics Engineer (dbt)')
        self.assertEqual(rec.match_score, 100.0)
        self.assertEqual(rec.matched_skills, ['dbt Core'])

        # Referenced skill cannot be deleted by admin
        self.client.force_login(self.admin_user)
        prot_skill = self.client.post(reverse('portal:admin_skill_delete', kwargs={'pk': dbt_skill.pk}))
        self.assertRedirects(prot_skill, reverse('portal:admin_skills'))
        self.assertTrue(Skill.objects.filter(pk=dbt_skill.pk).exists())

        # Unused skill can be deleted
        unused = Skill.objects.create(name='TempUnusedSkill')
        del_skill = self.client.post(reverse('portal:admin_skill_delete', kwargs={'pk': unused.pk}))
        self.assertRedirects(del_skill, reverse('portal:admin_skills'))
        self.assertFalse(Skill.objects.filter(pk=unused.pk).exists())

    def test_admin_user_management_analytics_and_csv_export(self):
        self.client.force_login(self.admin_user)

        # Deactivate & reactivate normal user
        self.client.post(reverse('portal:admin_user_toggle', kwargs={'pk': self.normal_user.pk}))
        self.normal_user.refresh_from_db()
        self.assertFalse(self.normal_user.is_active)

        self.client.post(reverse('portal:admin_user_toggle', kwargs={'pk': self.normal_user.pk}))
        self.normal_user.refresh_from_db()
        self.assertTrue(self.normal_user.is_active)

        # Admin cannot deactivate or delete own account
        self_toggle = self.client.post(reverse('portal:admin_user_toggle', kwargs={'pk': self.admin_user.pk}))
        self.assertEqual(self_toggle.status_code, 403)
        self_delete = self.client.post(reverse('portal:admin_user_delete', kwargs={'pk': self.admin_user.pk}))
        self.assertEqual(self_delete.status_code, 403)

        # Analytics & Dashboard load with real counts
        dash = self.client.get(reverse('portal:admin_dashboard'))
        self.assertEqual(dash.status_code, 200)
        self.assertEqual(dash.context['total_jobs'], 30)
        analytics = self.client.get(reverse('portal:admin_analytics'))
        self.assertEqual(analytics.status_code, 200)

        # CSV exports work and do not expose private resume text
        for export_type, expected_header in [
            ('jobs', b'ID,Title,Category'),
            ('skills', b'ID,Skill Name,Associated Jobs Count'),
            ('analytics', b'Section,Metric,Value'),
        ]:
            csv_resp = self.client.get(reverse('portal:admin_export_csv'), {'type': export_type})
            self.assertEqual(csv_resp.status_code, 200)
            self.assertEqual(csv_resp['Content-Type'], 'text/csv')
            self.assertIn(expected_header, csv_resp.content)

        # Delete normal user cleans up account
        del_user = self.client.post(reverse('portal:admin_user_delete', kwargs={'pk': self.normal_user.pk}))
        self.assertRedirects(del_user, reverse('portal:admin_users'))
        self.assertFalse(User.objects.filter(pk=self.normal_user.pk).exists())


class EmployerAndRecruitmentTests(TestCase):
    """Comprehensive tests for 3-role auth, Employer Portal, JobApplication, ReportLab PDF, Status & Interviews."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.temp_media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())
        call_command('seed_employers', stdout=StringIO())

    def setUp(self):
        self.admin_user = User.objects.create_user(
            username='ext_admin', email='ext_admin@example.com', password='AdminPassword123!', is_staff=True
        )
        self.seeker = User.objects.create_user(
            username='ext_seeker', email='ext_seeker@example.com', password='UserPassword123!'
        )
        self.other_seeker = User.objects.create_user(
            username='ext_other_seeker', email='other@example.com', password='UserPassword123!'
        )
        self.emp1 = EmployerProfile.objects.get(user__username='demo_emp_vision')
        self.emp2 = EmployerProfile.objects.get(user__username='demo_emp_analytics')
        self.cv_job = Job.objects.get(title='Computer Vision Engineer')
        self.ds_job = Job.objects.get(title='Data Scientist')

    def _upload_cv_resume(self, user):
        self.client.force_login(user)
        pdf_bytes = _build_synthetic_pdf('Skills: Python, OpenCV, PyTorch, YOLO, SQL.')
        self.client.post(reverse('portal:analyze'), {
            'file': SimpleUploadedFile('candidate_cv.pdf', pdf_bytes, content_type='application/pdf'),
        })
        return Resume.objects.filter(user=user).first()

    def _valid_app_payload(self, resume_id):
        return {
            'resume_id': resume_id,
            'full_name': 'Priya Sharma',
            'email': 'priya@example.com',
            'phone': '9876543210',
            'current_location': 'Bengaluru',
            'highest_qualification': 'MSc Data Science',
            'university': 'Christ University',
            'graduation_year': 2026,
            'work_experience': '1 year',
            'github_url': 'https://github.com/priya-demo',
            'linkedin_url': 'https://linkedin.com/in/priya-demo',
            'statement_of_interest': 'Passionate about building scalable Computer Vision and PyTorch systems.',
            'consent_given': 'on',
        }

    def test_employer_registration_pending_approval_and_role_redirect(self):
        reg_resp = self.client.post(reverse('portal:employer_signup'), {
            'username': 'new_emp',
            'email': 'new_emp@example.com',
            'company_name': 'FutureAI Corp',
            'company_email': 'hr@futureai.example',
            'company_location': 'Mumbai',
            'company_description': 'AI research startup.',
            'password1': 'StrongPass123!',
            'password2': 'StrongPass123!',
        })
        self.assertRedirects(reg_resp, reverse('portal:login'))
        emp = EmployerProfile.objects.get(user__username='new_emp')
        self.assertEqual(emp.approval_status, 'PENDING')

        # Pending employer cannot log in to employer portal
        pending_login = self.client.post(reverse('portal:login'), {
            'username': 'new_emp',
            'password': 'StrongPass123!',
        })
        self.assertContains(pending_login, 'pending administrator approval')

        # Direct access when forced fails with 403
        self.client.force_login(emp.user)
        self.assertEqual(self.client.get(reverse('portal:employer_dashboard')).status_code, 403)
        self.client.post(reverse('portal:logout'))

        # Admin approves employer -> login redirects to employer_dashboard
        self.client.force_login(self.admin_user)
        self.client.post(reverse('portal:admin_employer_approve', kwargs={'pk': emp.pk}))
        self.client.post(reverse('portal:logout'))

        emp_login = self.client.post(reverse('portal:login'), {
            'username': 'new_emp',
            'password': 'StrongPass123!',
        })
        self.assertRedirects(emp_login, reverse('portal:employer_dashboard'))

    def test_application_submission_pdf_generation_and_snapshot_preservation(self):
        resume = self._upload_cv_resume(self.seeker)

        # Prefilled form loads
        get_resp = self.client.get(reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}))
        self.assertEqual(get_resp.status_code, 200)
        self.assertContains(get_resp, '80%')

        # Invalid form (missing consent) rejected
        bad_payload = self._valid_app_payload(resume.id)
        del bad_payload['consent_given']
        bad_resp = self.client.post(reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}), bad_payload)
        self.assertEqual(bad_resp.status_code, 200)
        self.assertEqual(JobApplication.objects.count(), 0)

        # Valid submission creates application, PDF, and initial status history
        ok_resp = self.client.post(
            reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}),
            self._valid_app_payload(resume.id),
        )
        app = JobApplication.objects.get(applicant=self.seeker, job=self.cv_job)
        self.assertRedirects(ok_resp, reverse('portal:application_detail', kwargs={'pk': app.pk}))
        self.assertEqual(app.status, JobApplication.STATUS_SUBMITTED)
        self.assertEqual(app.match_score_snapshot, 80.0)
        self.assertTrue(app.application_pdf.storage.exists(app.application_pdf.name))
        self.assertTrue(app.resume_copy.storage.exists(app.resume_copy.name))
        self.assertEqual(app.status_history.count(), 1)

        # Generated PDF starts with %PDF-
        dl_pdf = self.client.get(reverse('portal:download_application_pdf', kwargs={'pk': app.pk}))
        self.assertEqual(dl_pdf.status_code, 200)
        pdf_content = b''.join(dl_pdf.streaming_content)
        dl_pdf.close()
        self.assertTrue(pdf_content.startswith(b'%PDF-'))

        # Duplicate application redirects to existing application
        dup_resp = self.client.get(reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}))
        self.assertRedirects(dup_resp, reverse('portal:application_detail', kwargs={'pk': app.pk}))

        # Even if user deletes original resume from Analysis History, immutable resume_copy & PDF remain accessible!
        self.client.post(reverse('portal:delete_resume', kwargs={'pk': resume.pk}))
        app.refresh_from_db()
        self.assertIsNone(app.resume)
        dl_resume = self.client.get(reverse('portal:download_application_resume', kwargs={'pk': app.pk}))
        self.assertEqual(dl_resume.status_code, 200)
        dl_resume.close()

    def test_closed_job_expired_deadline_unauth_resume_and_pdf_failure_rollback(self):
        resume = self._upload_cv_resume(self.seeker)
        other_resume = self._upload_cv_resume(self.other_seeker)

        # Unauthorized resume selection returns 404
        self.client.force_login(self.seeker)
        unauth_res = self.client.get(
            reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}),
            {'resume_id': other_resume.id},
        )
        self.assertEqual(unauth_res.status_code, 404)

        # Closed job rejected
        self.cv_job.accepts_applications = False
        self.cv_job.save()
        closed_resp = self.client.get(reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}))
        self.assertRedirects(closed_resp, reverse('portal:job_detail', kwargs={'pk': self.cv_job.pk}))
        self.cv_job.accepts_applications = True
        self.cv_job.save()

        # Expired deadline rejected
        self.cv_job.application_deadline = timezone.localdate() - timedelta(days=1)
        self.cv_job.save()
        exp_resp = self.client.get(reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}))
        self.assertRedirects(exp_resp, reverse('portal:job_detail', kwargs={'pk': self.cv_job.pk}))
        self.cv_job.application_deadline = None
        self.cv_job.save()

        # PDF generation failure rolls back transaction cleanly
        with patch('portal.application_views.generate_application_pdf_bytes', side_effect=RuntimeError('PDF error')):
            fail_resp = self.client.post(
                reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}),
                self._valid_app_payload(resume.id),
            )
            self.assertEqual(fail_resp.status_code, 200)
            self.assertContains(fail_resp, 'Unable to generate the application PDF')
            self.assertEqual(JobApplication.objects.count(), 0)

    def test_employer_portal_transitions_interviews_privacy_and_withdrawal(self):
        resume = self._upload_cv_resume(self.seeker)
        self.client.post(
            reverse('portal:apply_for_job', kwargs={'job_pk': self.cv_job.pk}),
            self._valid_app_payload(resume.id),
        )
        app = JobApplication.objects.get(applicant=self.seeker, job=self.cv_job)

        # Other employer (emp2) cannot access emp1's application or documents
        self.client.force_login(self.emp2.user)
        self.assertEqual(
            self.client.get(reverse('portal:employer_application_detail', kwargs={'pk': app.pk})).status_code,
            404,
        )
        self.assertEqual(
            self.client.get(reverse('portal:download_application_pdf', kwargs={'pk': app.pk})).status_code,
            403,
        )

        # Assigned employer (emp1) reviews, searches, and updates status
        self.client.force_login(self.emp1.user)
        search_resp = self.client.get(reverse('portal:employer_applications'), {'q': 'Priya', 'skill': 'PyTorch'})
        self.assertContains(search_resp, 'Priya Sharma')

        # Invalid direct jump Submitted -> Selected rejected
        self.client.post(reverse('portal:employer_update_status', kwargs={'pk': app.pk}), {
            'new_status': JobApplication.STATUS_SELECTED,
        })
        app.refresh_from_db()
        self.assertEqual(app.status, JobApplication.STATUS_SUBMITTED)

        # Valid transitions: Submitted -> Under Review -> Shortlisted (with private notes)
        self.client.post(reverse('portal:employer_update_status', kwargs={'pk': app.pk}), {
            'new_status': JobApplication.STATUS_UNDER_REVIEW,
            'candidate_remarks': 'Profile under technical review.',
            'private_notes': 'SECRET_INTERNAL_NOTE_DO_NOT_EXPOSE',
        })
        self.client.post(reverse('portal:employer_update_status', kwargs={'pk': app.pk}), {
            'new_status': JobApplication.STATUS_SHORTLISTED,
            'candidate_remarks': 'Shortlisted for interview.',
        })
        app.refresh_from_db()
        self.assertEqual(app.status, JobApplication.STATUS_SHORTLISTED)

        # Schedule & reschedule interview
        future_dt = (timezone.now() + timedelta(days=3)).strftime('%Y-%m-%dT%H:%M')
        self.client.post(reverse('portal:employer_schedule_interview', kwargs={'pk': app.pk}), {
            'scheduled_at': future_dt,
            'mode': Interview.MODE_ONLINE,
            'meeting_link': 'https://meet.example.com/interview1',
            'instructions': 'Join 5 minutes early.',
        })
        app.refresh_from_db()
        self.assertEqual(app.status, JobApplication.STATUS_INTERVIEW_SCHEDULED)
        self.assertEqual(app.interview.reschedule_count, 0)

        future_dt2 = (timezone.now() + timedelta(days=5)).strftime('%Y-%m-%dT%H:%M')
        self.client.post(reverse('portal:employer_schedule_interview', kwargs={'pk': app.pk}), {
            'scheduled_at': future_dt2,
            'mode': Interview.MODE_ONLINE,
            'meeting_link': 'https://meet.example.com/interview2',
        })
        app.interview.refresh_from_db()
        self.assertEqual(app.interview.reschedule_count, 1)

        # Job seeker sees interview & remarks, but NEVER private_notes!
        self.client.force_login(self.seeker)
        detail_resp = self.client.get(reverse('portal:application_detail', kwargs={'pk': app.pk}))
        self.assertContains(detail_resp, 'https://meet.example.com/interview2')
        self.assertContains(detail_resp, 'Shortlisted for interview.')
        self.assertNotContains(detail_resp, 'SECRET_INTERNAL_NOTE_DO_NOT_EXPOSE')

        # Other seeker cannot view or withdraw
        self.client.force_login(self.other_seeker)
        self.assertEqual(self.client.get(reverse('portal:application_detail', kwargs={'pk': app.pk})).status_code, 404)

        # Seeker withdraws application (becomes final)
        self.client.force_login(self.seeker)
        self.client.post(reverse('portal:withdraw_application', kwargs={'pk': app.pk}))
        app.refresh_from_db()
        self.assertEqual(app.status, JobApplication.STATUS_WITHDRAWN)

        # Admin recruitment analytics & CSV export work
        self.client.force_login(self.admin_user)
        rec_csv = self.client.get(reverse('portal:admin_export_csv'), {'type': 'recruitment'})
        self.assertEqual(rec_csv.status_code, 200)
        self.assertIn(b'Total Applications,1', rec_csv.content)


def _build_test_image_bytes(fmt='PNG'):
    """Create a valid in-memory PNG or JPEG image using Pillow."""
    buf = BytesIO()
    img = Image.new('RGB', (40, 40), color=(30, 58, 138))
    img.save(buf, format=fmt)
    return buf.getvalue()


class Lab8ProfileImageTests(TestCase):
    """Verify Lab 8 profile image upload, preview, replace, remove, validation, persistence, and auth."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.temp_media = tempfile.mkdtemp()
        cls.override = override_settings(MEDIA_ROOT=cls.temp_media)
        cls.override.enable()

    @classmethod
    def tearDownClass(cls):
        cls.override.disable()
        shutil.rmtree(cls.temp_media, ignore_errors=True)
        super().tearDownClass()

    @classmethod
    def setUpTestData(cls):
        call_command('seed_jobs', stdout=StringIO())
        call_command('seed_employers', stdout=StringIO())

    def setUp(self):
        self.seeker = User.objects.create_user(
            username='lab8_seeker', email='lab8@example.com', password='UserPass123!'
        )
        self.emp = EmployerProfile.objects.get(user__username='demo_emp_vision')

    def test_default_avatar_and_unauthorized_access(self):
        # Anonymous users cannot upload or remove profile images
        up_resp = self.client.post(reverse('portal:upload_profile_image'))
        self.assertEqual(up_resp.status_code, 302)
        rm_resp = self.client.post(reverse('portal:remove_profile_image'))
        self.assertEqual(rm_resp.status_code, 302)

        # Authenticated seeker sees default avatar before uploading
        self.client.force_login(self.seeker)
        dash = self.client.get(reverse('portal:dashboard'))
        self.assertContains(dash, 'default-avatar.svg')

    def test_upload_replace_remove_and_persistence_across_logout_login(self):
        self.client.force_login(self.seeker)

        # 1. Upload valid PNG
        png_bytes = _build_test_image_bytes('PNG')
        resp1 = self.client.post(
            reverse('portal:upload_profile_image'),
            {'profile_image': SimpleUploadedFile('avatar1.png', png_bytes, content_type='image/png')},
            follow=True,
        )
        self.assertEqual(resp1.status_code, 200)
        profile = UserProfile.objects.get(user=self.seeker)
        first_name = profile.profile_image.name
        self.assertTrue(profile.profile_image.storage.exists(first_name))
        self.assertContains(resp1, profile.profile_image.url)

        # 2. Persists across logout and subsequent login
        self.client.post(reverse('portal:logout'))
        self.client.post(reverse('portal:login'), {
            'username': 'lab8_seeker',
            'password': 'UserPass123!',
        })
        dash = self.client.get(reverse('portal:dashboard'))
        self.assertContains(dash, profile.profile_image.url)

        # 3. Replace with JPEG -> old file removed, new file exists
        jpg_bytes = _build_test_image_bytes('JPEG')
        resp2 = self.client.post(
            reverse('portal:upload_profile_image'),
            {'profile_image': SimpleUploadedFile('avatar2.jpg', jpg_bytes, content_type='image/jpeg')},
            follow=True,
        )
        self.assertEqual(resp2.status_code, 200)
        profile.refresh_from_db()
        second_name = profile.profile_image.name
        self.assertNotEqual(first_name, second_name)
        self.assertFalse(profile.profile_image.storage.exists(first_name))
        self.assertTrue(profile.profile_image.storage.exists(second_name))

        # 4. Remove image -> file deleted, default avatar restored
        rm_resp = self.client.post(reverse('portal:remove_profile_image'), follow=True)
        self.assertEqual(rm_resp.status_code, 200)
        profile.refresh_from_db()
        self.assertFalse(bool(profile.profile_image))
        self.assertFalse(profile.profile_image.storage.exists(second_name))
        self.assertContains(rm_resp, 'default-avatar.svg')

    def test_employer_profile_image_and_invalid_oversized_rejection(self):
        self.client.force_login(self.emp.user)

        # Invalid extension / non-image content rejected
        fake_png = SimpleUploadedFile('fake.png', b'not-an-image', content_type='image/png')
        bad_resp = self.client.post(reverse('portal:upload_profile_image'), {'profile_image': fake_png}, follow=True)
        self.assertEqual(bad_resp.status_code, 200)
        self.assertFalse(UserProfile.objects.filter(user=self.emp.user, profile_image__gt='').exists())

        # Oversized file (> 5 MB) rejected
        big_file = SimpleUploadedFile('big.png', b'0' * (5 * 1024 * 1024 + 50), content_type='image/png')
        big_resp = self.client.post(reverse('portal:upload_profile_image'), {'profile_image': big_file}, follow=True)
        self.assertEqual(big_resp.status_code, 200)
        self.assertFalse(UserProfile.objects.filter(user=self.emp.user, profile_image__gt='').exists())

        # Valid upload for employer succeeds and displays on employer dashboard
        png_bytes = _build_test_image_bytes('PNG')
        ok_resp = self.client.post(
            reverse('portal:upload_profile_image'),
            {'profile_image': SimpleUploadedFile('emp_logo.png', png_bytes, content_type='image/png')},
            follow=True,
        )
        self.assertEqual(ok_resp.status_code, 200)
        emp_profile = UserProfile.objects.get(user=self.emp.user)
        emp_dash = self.client.get(reverse('portal:employer_dashboard'))
        self.assertContains(emp_dash, emp_profile.profile_image.url)
