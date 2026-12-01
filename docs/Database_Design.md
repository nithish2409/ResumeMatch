# Database Design — ResumeMatch

## 1. Relational Schema Overview

ResumeMatch uses **SQLite** (`db.sqlite3`) managed through **Django ORM**. The schema separates core domain entities (`auth_user`, `portal_job`, `portal_skill`, `portal_resume`) from associative junction tables (`portal_jobskill`, `portal_resumeskill`) and recommendation snapshots (`portal_recommendation`).

## 2. Integrity Constraints

1. **Entity Integrity (Primary Keys):** Every table has an auto-incrementing surrogate primary key `id`.
2. **Domain & Uniqueness Constraints:**
   - `Skill.name` is `UNIQUE` (`max_length=100`).
   - `Job.title` is `UNIQUE` (`max_length=150`).
   - `Job.category`, `Job.experience_level`, and `Resume.analysis_status` use controlled choice domains.
3. **Referential Integrity (Foreign Keys):**
   - All foreign keys enforce `ON DELETE CASCADE` so deleting a `User`, `Resume`, `Job`, or `Skill` cleanly removes dependent junction and recommendation rows without orphan records.
4. **Composite Uniqueness Constraints:**
   - `unique_job_skill` on `(job_id, skill_id)` in `JobSkill` prevents assigning the same skill twice to a job.
   - `unique_resume_skill` on `(resume_id, skill_id)` in `ResumeSkill` prevents recording duplicate extracted skills for a resume.
   - `unique_resume_job_recommendation` on `(resume_id, job_id)` in `Recommendation` ensures at most one recommendation score per resume-job pair.
5. **Check Constraints:**
   - `check_match_score_range` enforces `0.0 <= match_score <= 100.0` at the database level.

## 3. Design Note on Recommendation JSON Fields

`Recommendation.matched_skills` and `Recommendation.missing_skills` use `JSONField` to store **point-in-time result snapshots** of the skills matched and missing at the moment a resume was analyzed.

- **Why snapshots are used:** If an administrator later edits a `Job`'s required skills, historical `Recommendation` records should still reflect the exact explanation (`matched_skills` and `missing_skills`) that produced the stored `match_score` at analysis time.
- **Academic transparency:** These two JSON columns are intentionally denormalized result snapshots rather than strictly atomic 1NF attributes, whereas all core entity relationships (`JobSkill`, `ResumeSkill`) are fully normalized.

## 4. SQL Demonstration Scripts (`database/`)

| Script | Concepts Demonstrated |
| :--- | :--- |
| `database/ddl.sql` | `CREATE TABLE`, `ALTER TABLE`, `DROP TABLE` on isolated demo tables |
| `database/dml.sql` | `INSERT`, `UPDATE`, `DELETE`, `SELECT`, `DISTINCT`, `WHERE`, `LIKE`, `IN`, `BETWEEN`, `IS NULL`, `ORDER BY` |
| `database/joins.sql` | `INNER JOIN`, `LEFT JOIN`, `CROSS JOIN` across Django tables |
| `database/aggregate_functions.sql` | `COUNT`, `SUM`, `AVG`, `MIN`, `MAX`, `GROUP BY`, `HAVING` |
| `database/subqueries.sql` | Scalar & `IN` nested subqueries (above-average skill counts, skill-based job lookup, score thresholds) |
| `database/set_operations.sql` | `UNION`, `UNION ALL`, `INTERSECT`, `EXCEPT` |
| `database/views.sql` | `CREATE VIEW vw_job_skill_summary` using `GROUP_CONCAT` and `LEFT JOIN` |
| `database/constraints.sql` | `PRIMARY KEY`, `FOREIGN KEY`, `UNIQUE`, `NOT NULL`, `CHECK`, composite uniqueness |

## 5. SQLite Syllabus Scope & Theoretical Concepts

SQLite is the sole application database used in ResumeMatch. The following database-specific syllabus topics are **not implemented in SQLite** and are documented theoretically:

- **Oracle PL/SQL (Stored Procedures, Functions, Cursors, Triggers):** SQLite is an embedded serverless engine without a procedural PL/SQL runtime. In ResumeMatch, business workflows (seeding, skill extraction, recommendation scoring) are implemented in Python/Django within `transaction.atomic()` blocks.
- **Database-Level `GRANT` and `REVOKE`:** SQLite stores the database as a single local file and relies on OS filesystem permissions rather than multi-user SQL `GRANT`/`REVOKE` statements. Role-based access control is enforced at the application layer via Django `auth_user`, `auth_group`, `is_staff`, and ownership checks.
- **Standard SQL Assertions (`CREATE ASSERTION`):** SQLite (and most mainstream RDBMS) does not support schema-wide `CREATE ASSERTION`. Row-level invariants are enforced via `CHECK` constraints (`check_match_score_range`), `UNIQUE` constraints, and Django form/model validation.
- **MongoDB-Specific Commands & NoSQL Document Collections:** MongoDB (`db.collection.find()`, `$match`, `$group`, BSON documents) is a document-oriented NoSQL store. ResumeMatch uses a normalized relational schema in SQLite, using `JSONField` only for `Recommendation` snapshot arrays.
- **Distributed Database Sharding and Replication:** SQLite operates as a single-node embedded file database without built-in horizontal sharding or multi-node master-replica replication.
