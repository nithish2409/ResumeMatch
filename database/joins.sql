-- SQL Joins Demonstration Script (SQLite)
-- Uses actual Django-generated tables: portal_job, portal_jobskill, portal_skill, portal_resume, auth_user.

-- 1. INNER JOIN: List all active job profiles with their required skills
SELECT j.id AS job_id, j.title, j.category, s.name AS required_skill
FROM portal_job AS j
INNER JOIN portal_jobskill AS js ON j.id = js.job_id
INNER JOIN portal_skill AS s ON js.skill_id = s.id
WHERE j.is_active = 1
ORDER BY j.id, s.name;

-- 2. LEFT JOIN: List all skills and any jobs that require them (including unused skills if any)
SELECT s.name AS skill_name, j.title AS job_title
FROM portal_skill AS s
LEFT JOIN portal_jobskill AS js ON s.id = js.skill_id
LEFT JOIN portal_job AS j ON js.job_id = j.id
ORDER BY s.name, j.title;

-- 3. LEFT JOIN: List users and their uploaded resumes (including users with 0 resumes)
SELECT u.username, r.original_filename, r.analysis_status
FROM auth_user AS u
LEFT JOIN portal_resume AS r ON u.id = r.user_id
ORDER BY u.username;

-- 4. CROSS JOIN: Cartesian product of experience levels and top 3 categories (limited)
SELECT DISTINCT j1.category, j2.experience_level
FROM (SELECT DISTINCT category FROM portal_job LIMIT 3) AS j1
CROSS JOIN (SELECT DISTINCT experience_level FROM portal_job) AS j2
ORDER BY j1.category, j2.experience_level;
