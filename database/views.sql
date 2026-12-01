-- SQL Views Demonstration Script (SQLite)

DROP VIEW IF EXISTS vw_job_skill_summary;

CREATE VIEW vw_job_skill_summary AS
SELECT
    j.id AS job_id,
    j.title,
    j.category,
    j.experience_level,
    j.is_active,
    COUNT(js.skill_id) AS required_skill_count,
    GROUP_CONCAT(s.name, ', ') AS required_skills
FROM portal_job AS j
LEFT JOIN portal_jobskill AS js ON j.id = js.job_id
LEFT JOIN portal_skill AS s ON js.skill_id = s.id
GROUP BY j.id, j.title, j.category, j.experience_level, j.is_active;

-- Query the view
SELECT job_id, title, category, required_skill_count, required_skills
FROM vw_job_skill_summary
WHERE is_active = 1
ORDER BY job_id;
