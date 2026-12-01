-- Aggregate Functions, GROUP BY, and HAVING Demonstration Script (SQLite)

-- 1. COUNT, MIN, MAX, AVG, SUM of required skills per job
SELECT
    COUNT(*) AS total_jobs,
    SUM(skill_count) AS total_skill_links,
    ROUND(AVG(skill_count), 2) AS avg_skills_per_job,
    MIN(skill_count) AS min_skills,
    MAX(skill_count) AS max_skills
FROM (
    SELECT j.id, COUNT(js.skill_id) AS skill_count
    FROM portal_job AS j
    LEFT JOIN portal_jobskill AS js ON j.id = js.job_id
    GROUP BY j.id
);

-- 2. GROUP BY category: Number of jobs per category
SELECT category, COUNT(*) AS job_count
FROM portal_job
WHERE is_active = 1
GROUP BY category
ORDER BY job_count DESC, category ASC;

-- 3. GROUP BY + HAVING: Skills required by 5 or more job profiles
SELECT s.name AS skill_name, COUNT(js.job_id) AS demand_count
FROM portal_skill AS s
INNER JOIN portal_jobskill AS js ON s.id = js.skill_id
GROUP BY s.id, s.name
HAVING COUNT(js.job_id) >= 5
ORDER BY demand_count DESC, s.name ASC;
