import re
from pypdf import PdfReader

from portal.models import Skill

# Canonical skill name -> list of recognized surface forms / aliases
SKILL_ALIASES = {
    'Machine Learning': ['Machine Learning', 'ML'],
    'Deep Learning': ['Deep Learning', 'DL'],
    'NLP': ['NLP', 'Natural Language Processing'],
    'LLM': ['LLM', 'LLMs', 'Large Language Model', 'Large Language Models'],
    'RAG': ['RAG', 'Retrieval-Augmented Generation', 'Retrieval Augmented Generation'],
    'CNN': ['CNN', 'CNNs', 'Convolutional Neural Network', 'Convolutional Neural Networks'],
    'Scikit-learn': ['Scikit-learn', 'Scikit learn', 'sklearn'],
    'PostgreSQL': ['PostgreSQL', 'Postgres'],
    'REST API': ['REST API', 'RESTful API', 'REST APIs', 'RESTful APIs'],
    'CI/CD': ['CI/CD', 'CI CD'],
}


def extract_text_from_pdf(file_obj):
    """
    Extract and normalize text from a text-based PDF file using pypdf.

    Returns a tuple: (success: bool, extracted_text: str, error_message: str).
    If the PDF is readable but contains no extractable text, success is False
    and error_message explains that no extractable text was found.
    """
    try:
        file_obj.seek(0)
        reader = PdfReader(file_obj)
        pages_text = []
        for page in reader.pages:
            page_text = page.extract_text() or ''
            if page_text:
                pages_text.append(page_text)
        raw_text = ' '.join(pages_text)
        normalized_text = re.sub(r'\s+', ' ', raw_text).strip()
    except Exception:
        return (
            False,
            '',
            'Unable to read the uploaded PDF file. It may be corrupted or unsupported.',
        )
    finally:
        try:
            file_obj.seek(0)
        except Exception:
            pass

    if not normalized_text:
        return (
            False,
            '',
            'The uploaded PDF does not contain extractable text (for example, it may be a scanned image).',
        )

    return True, normalized_text, ''


def _build_skill_pattern(term):
    """
    Build a case-insensitive regex pattern that avoids partial-word false positives
    (e.g., prevents 'R' matching inside 'React', 'Java' inside 'JavaScript', 'Git' inside 'GitHub').
    """
    escaped = re.escape(term)
    return re.compile(rf'(?<![A-Za-z0-9_]){escaped}(?![A-Za-z0-9_])', re.IGNORECASE)


def extract_skills_from_text(text, skill_names=None):
    """
    Identify technical skills from normalized resume text against the master Skill table.

    Returns a sorted, deduplicated list of canonical skill names.
    """
    if not text:
        return []

    if skill_names is None:
        skill_names = list(Skill.objects.values_list('name', flat=True))

    matched = []
    seen = set()

    for canonical_name in skill_names:
        variants = SKILL_ALIASES.get(canonical_name, [canonical_name])
        if canonical_name not in variants:
            variants = [canonical_name] + list(variants)

        for variant in variants:
            pattern = _build_skill_pattern(variant)
            if pattern.search(text):
                if canonical_name not in seen:
                    seen.add(canonical_name)
                    matched.append(canonical_name)
                break

    return sorted(matched)
