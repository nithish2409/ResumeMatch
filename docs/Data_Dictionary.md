# Data Dictionary — ResumeMatch

## 1. `portal_skill` (`Skill`)

| Column | Type | Constraints | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PRIMARY KEY`, `AUTO_INCREMENT` | Auto | Surrogate primary key |
| `name` | `VARCHAR(100)` | `NOT NULL`, `UNIQUE` | — | Canonical technical skill name |

## 2. `portal_job` (`Job`)

| Column | Type | Constraints | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PRIMARY KEY`, `AUTO_INCREMENT` | Auto | Surrogate primary key |
| `title` | `VARCHAR(150)` | `NOT NULL`, `UNIQUE` | — | Unique career profile title |
| `category` | `VARCHAR(100)` | `NOT NULL` | — | AI/Data Science domain category |
| `description` | `TEXT` | `NOT NULL` | — | Role summary and responsibilities |
| `experience_level` | `VARCHAR(50)` | `NOT NULL` | `'Mid Level'` | Entry Level, Mid Level, or Senior Level |
| `is_active` | `BOOLEAN` | `NOT NULL` | `True` | Controls whether job is included in matching |
| `created_at` | `DATETIME` | `NOT NULL` | Auto (`now`) | Creation timestamp |
| `updated_at` | `DATETIME` | `NOT NULL` | Auto (`now`) | Last modification timestamp |

## 3. `portal_jobskill` (`JobSkill`)

| Column | Type | Constraints | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PRIMARY KEY`, `AUTO_INCREMENT` | Auto | Surrogate primary key |
| `job_id` | `BIGINT` | `NOT NULL`, `FK -> portal_job(id) ON DELETE CASCADE` | — | Referenced job profile |
| `skill_id` | `BIGINT` | `NOT NULL`, `FK -> portal_skill(id) ON DELETE CASCADE` | — | Required technical skill |

*Composite Constraint:* `UNIQUE (job_id, skill_id)` (`unique_job_skill`).

## 4. `portal_resume` (`Resume`)

| Column | Type | Constraints | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PRIMARY KEY`, `AUTO_INCREMENT` | Auto | Surrogate primary key |
| `user_id` | `INTEGER` | `NOT NULL`, `FK -> auth_user(id) ON DELETE CASCADE` | — | Owner user account |
| `file` | `VARCHAR(100)` | `NOT NULL` | — | Stored file path under `media/resumes/` |
| `original_filename` | `VARCHAR(255)` | `NOT NULL` | — | Original uploaded PDF filename |
| `extracted_text` | `TEXT` | `NOT NULL` (blank allowed) | `''` | Text extracted from the PDF |
| `analysis_status` | `VARCHAR(30)` | `NOT NULL` | `'PENDING'` | `PENDING`, `COMPLETED`, or `FAILED` |
| `uploaded_at` | `DATETIME` | `NOT NULL` | Auto (`now`) | Upload timestamp |

## 5. `portal_resumeskill` (`ResumeSkill`)

| Column | Type | Constraints | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PRIMARY KEY`, `AUTO_INCREMENT` | Auto | Surrogate primary key |
| `resume_id` | `BIGINT` | `NOT NULL`, `FK -> portal_resume(id) ON DELETE CASCADE` | — | Referenced resume |
| `skill_id` | `BIGINT` | `NOT NULL`, `FK -> portal_skill(id) ON DELETE CASCADE` | — | Extracted technical skill |

*Composite Constraint:* `UNIQUE (resume_id, skill_id)` (`unique_resume_skill`).

## 6. `portal_recommendation` (`Recommendation`)

| Column | Type | Constraints | Default | Description |
| :--- | :--- | :--- | :--- | :--- |
| `id` | `BIGINT` | `PRIMARY KEY`, `AUTO_INCREMENT` | Auto | Surrogate primary key |
| `resume_id` | `BIGINT` | `NOT NULL`, `FK -> portal_resume(id) ON DELETE CASCADE` | — | Analyzed resume |
| `job_id` | `BIGINT` | `NOT NULL`, `FK -> portal_job(id) ON DELETE CASCADE` | — | Recommended job profile |
| `match_score` | `REAL` | `NOT NULL`, `CHECK (match_score >= 0.0 AND match_score <= 100.0)` | — | Compatibility percentage (0–100) |
| `matched_skills` | `JSON` | `NOT NULL` | `[]` | Snapshot list of matched skill names |
| `missing_skills` | `JSON` | `NOT NULL` | `[]` | Snapshot list of missing skill names |
| `created_at` | `DATETIME` | `NOT NULL` | Auto (`now`) | Recommendation timestamp |

*Composite Constraint:* `UNIQUE (resume_id, job_id)` (`unique_resume_job_recommendation`).
