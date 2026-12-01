from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_application_pdf_bytes(application):
    """
    Generate a clean, multi-page-safe application summary PDF from the saved
    JobApplication snapshot using ReportLab.
    """
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=f'Application APP-{application.pk}',
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'AppTitle',
        parent=styles['Heading1'],
        fontSize=16,
        textColor=colors.HexColor('#1e3a8a'),
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        'AppSubtitle',
        parent=styles['Normal'],
        fontSize=10,
        textColor=colors.HexColor('#475569'),
        spaceAfter=12,
    )
    section_style = ParagraphStyle(
        'SectionHeading',
        parent=styles['Heading2'],
        fontSize=12,
        textColor=colors.HexColor('#1e3a8a'),
        spaceBefore=10,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        'BodyTextCustom',
        parent=styles['Normal'],
        fontSize=10,
        leading=14,
        textColor=colors.HexColor('#0f172a'),
    )

    def p(text):
        return Paragraph(escape(str(text or 'N/A')).replace('\n', '<br/>'), body_style)

    elements = []
    elements.append(Paragraph('ResumeMatch — Job Application Summary', title_style))
    elements.append(
        Paragraph(
            f'Application ID: <b>APP-{application.pk}</b> &nbsp;|&nbsp; '
            f'Submitted: {application.created_at.strftime("%Y-%m-%d %H:%M UTC")} &nbsp;|&nbsp; '
            f'Status: <b>{escape(application.status)}</b>',
            subtitle_style,
        )
    )

    # Role & Match Overview Table
    elements.append(Paragraph('1. Position &amp; Compatibility Snapshot', section_style))
    role_data = [
        [p('Job Title'), p(application.job_title_snapshot)],
        [p('Company Name'), p(application.company_name_snapshot)],
        [p('Skill Match Score'), p(f'{application.match_score_snapshot:.0f}%')],
        [p('Original Resume'), p(application.original_resume_filename)],
    ]
    role_table = Table(role_data, colWidths=[1.8 * inch, 4.9 * inch])
    role_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f1f5f9')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(role_table)

    # Candidate Information
    elements.append(Paragraph('2. Candidate Personal &amp; Academic Information', section_style))
    cand_data = [
        [p('Full Name'), p(application.full_name)],
        [p('Email'), p(application.email)],
        [p('Phone'), p(application.phone)],
        [p('Current Location'), p(application.current_location)],
        [p('Highest Qualification'), p(application.highest_qualification)],
        [p('University / College'), p(application.university)],
        [p('Graduation Year'), p(application.graduation_year)],
        [p('Work Experience'), p(application.work_experience)],
        [p('GitHub / Portfolio'), p(application.github_url or 'Not provided')],
        [p('LinkedIn URL'), p(application.linkedin_url or 'Not provided')],
    ]
    cand_table = Table(cand_data, colWidths=[1.8 * inch, 4.9 * inch])
    cand_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f1f5f9')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(cand_table)

    # Skills Snapshot
    elements.append(Paragraph('3. Technical Skills Snapshot', section_style))
    extracted_str = ', '.join(application.extracted_skills_snapshot) or 'None detected'
    matched_str = ', '.join(application.matched_skills_snapshot) or 'None'
    missing_str = ', '.join(application.missing_skills_snapshot) or 'None'
    skills_data = [
        [p('Extracted Skills'), p(extracted_str)],
        [p('Matched Required Skills'), p(matched_str)],
        [p('Missing Skills'), p(missing_str)],
    ]
    skills_table = Table(skills_data, colWidths=[1.8 * inch, 4.9 * inch])
    skills_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#f1f5f9')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#cbd5e1')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('PADDING', (0, 0), (-1, -1), 6),
    ]))
    elements.append(skills_table)

    # Statement of Interest (supports long multi-paragraph text across pages)
    elements.append(Paragraph('4. Statement of Interest / Cover Letter', section_style))
    elements.append(Spacer(1, 4))
    elements.append(p(application.statement_of_interest))

    doc.build(elements)
    return buffer.getvalue()
