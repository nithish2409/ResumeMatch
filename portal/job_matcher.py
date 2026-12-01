from django.db import transaction

from portal.models import Job, Recommendation


def get_recommendation_level(score):
    """
    Map a numeric match score (0-100) to a recommendation level without gaps.
    """
    if score >= 80.0:
        return 'Highly recommended'
    if score >= 60.0:
        return 'Recommended'
    if score >= 40.0:
        return 'Moderate match'
    if score > 0.0:
        return 'Low match'
    return 'No match'


def generate_recommendations_for_resume(resume):
    """
    Compare a resume's extracted skills against all active jobs in SQLite,
    compute skill overlap percentages, rank top 5 positive matches, and
    atomically persist Recommendation records.
    """
    resume_skill_set = set(resume.skills.values_list('name', flat=True))
    active_jobs = Job.objects.filter(is_active=True).prefetch_related('skills').order_by('id')

    scored_candidates = []
    for job in active_jobs:
        required_skills = sorted(s.name for s in job.skills.all())
        required_set = set(required_skills)
        if not required_set:
            # Safely skip jobs with zero required skills (prevent division by zero)
            continue

        matched = sorted(resume_skill_set & required_set)
        if not matched:
            continue

        missing = sorted(required_set - resume_skill_set)
        score = round((len(matched) / len(required_set)) * 100.0, 2)

        scored_candidates.append({
            'job': job,
            'score': score,
            'matched_count': len(matched),
            'matched': matched,
            'missing': missing,
        })

    # Rank: 1. match_score desc, 2. matched_count desc, 3. job.id asc
    scored_candidates.sort(
        key=lambda item: (-item['score'], -item['matched_count'], item['job'].id)
    )
    top_five = scored_candidates[:5]

    with transaction.atomic():
        Recommendation.objects.filter(resume=resume).delete()
        created = []
        for item in top_five:
            created.append(
                Recommendation.objects.create(
                    resume=resume,
                    job=item['job'],
                    match_score=item['score'],
                    matched_skills=item['matched'],
                    missing_skills=item['missing'],
                )
            )

    return created
