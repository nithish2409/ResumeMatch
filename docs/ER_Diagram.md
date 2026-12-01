# Entity-Relationship Diagram — ResumeMatch

## Mermaid ER Diagram

```mermaid
erDiagram
    AUTH_USER ||--o{ PORTAL_RESUME : "uploads (1:N)"
    PORTAL_RESUME ||--o{ PORTAL_RESUMESKILL : "has (1:N)"
    PORTAL_SKILL ||--o{ PORTAL_RESUMESKILL : "referenced_by (1:N)"
    PORTAL_JOB ||--o{ PORTAL_JOBSKILL : "requires (1:N)"
    PORTAL_SKILL ||--o{ PORTAL_JOBSKILL : "required_in (1:N)"
    PORTAL_RESUME ||--o{ PORTAL_RECOMMENDATION : "receives (1:N)"
    PORTAL_JOB ||--o{ PORTAL_RECOMMENDATION : "matched_for (1:N)"

    AUTH_USER {
        int id PK
        string username UK
        string email
        string password
        boolean is_staff
        boolean is_active
    }

    PORTAL_SKILL {
        bigint id PK
        string name UK
    }

    PORTAL_JOB {
        bigint id PK
        string title UK
        string category
        text description
        string experience_level
        boolean is_active
        datetime created_at
        datetime updated_at
    }

    PORTAL_JOBSKILL {
        bigint id PK
        bigint job_id FK
        bigint skill_id FK
    }

    PORTAL_RESUME {
        bigint id PK
        int user_id FK
        string file
        string original_filename
        text extracted_text
        string analysis_status
        datetime uploaded_at
    }

    PORTAL_RESUMESKILL {
        bigint id PK
        bigint resume_id FK
        bigint skill_id FK
    }

    PORTAL_RECOMMENDATION {
        bigint id PK
        bigint resume_id FK
        bigint job_id FK
        float match_score
        json matched_skills
        json missing_skills
        datetime created_at
    }
```

## Cardinality & Mapping Constraints

| Relationship | Cardinality | Participation | Foreign Key & Deletion Policy |
| :--- | :---: | :--- | :--- |
| `User` → `Resume` | 1 : N | A user may upload zero or more resumes; every resume belongs to exactly one user (total participation on `Resume`). | `Resume.user_id` → `auth_user.id` (`ON DELETE CASCADE`) |
| `Job` ↔ `Skill` (via `JobSkill`) | M : N | A job requires one or more skills; a skill may be required by zero or more jobs. | `JobSkill.job_id`, `JobSkill.skill_id` (`ON DELETE CASCADE`), unique `(job_id, skill_id)` |
| `Resume` ↔ `Skill` (via `ResumeSkill`) | M : N | A resume contains zero or more extracted skills; a skill may appear in zero or more resumes. | `ResumeSkill.resume_id`, `ResumeSkill.skill_id` (`ON DELETE CASCADE`), unique `(resume_id, skill_id)` |
| `Resume` → `Recommendation` | 1 : N | A resume can have up to N recommendations (top 5 stored); each recommendation belongs to one resume. | `Recommendation.resume_id` (`ON DELETE CASCADE`) |
| `Job` → `Recommendation` | 1 : N | A job can appear in many recommendations; each recommendation references one job. | `Recommendation.job_id` (`ON DELETE CASCADE`), unique `(resume_id, job_id)` |
