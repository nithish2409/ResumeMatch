-- DML & Core SQL Query Clauses Demonstration Script (SQLite)
-- Uses an isolated temporary table for INSERT/UPDATE/DELETE and queries Django tables for SELECT.

DROP TABLE IF EXISTS demo_skill_notes;
CREATE TABLE demo_skill_notes (
    note_id INTEGER PRIMARY KEY AUTOINCREMENT,
    skill_name TEXT NOT NULL UNIQUE,
    priority_level INTEGER NOT NULL
);

-- INSERT
INSERT INTO demo_skill_notes (skill_name, priority_level) VALUES ('Python', 1);
INSERT INTO demo_skill_notes (skill_name, priority_level) VALUES ('SQL', 1);
INSERT INTO demo_skill_notes (skill_name, priority_level) VALUES ('Docker', 2);

-- UPDATE
UPDATE demo_skill_notes SET priority_level = 3 WHERE skill_name = 'Docker';

-- DELETE
DELETE FROM demo_skill_notes WHERE skill_name = 'Docker';

-- SELECT with DISTINCT, WHERE, LIKE, IN, BETWEEN, IS NULL, ORDER BY
SELECT DISTINCT category
FROM portal_job
WHERE is_active = 1
ORDER BY category ASC;

SELECT id, title, experience_level
FROM portal_job
WHERE title LIKE '%Engineer%'
  AND experience_level IN ('Entry Level', 'Mid Level')
  AND id BETWEEN 1 AND 30
ORDER BY id ASC;

SELECT id, original_filename, analysis_status
FROM portal_resume
WHERE extracted_text IS NULL OR extracted_text = '';

DROP TABLE demo_skill_notes;
