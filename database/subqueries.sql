-- Nested Subqueries Demonstration Script (SQLite)

-- 1. Jobs with above-average required skill counts
SELECT j.id, j.title, COUNT(js.skill_id) AS skill_count
FROM portal_job AS j
INNER JOIN portal_jobskill AS js ON j.id = js.job_id
GROUP BY j.id, j.title
HAVING COUNT(js.skill_id) > (
    SELECT AVG(cnt)
    FROM (
        SELECT COUNT(skill_id) AS cnt
        FROM portal_jobskill
        GROUP BY job_id
    )
)
ORDER BY skill_count DESC, j.id ASC;

-- 2. Jobs associated with a selected skill ('PyTorch') using a nested IN subquery
SELECT id, title, category
FROM portal_job
WHERE id IN (
    SELECT job_id
    FROM portal_jobskill
    WHERE skill_id = (
        SELECT id FROM portal_skill WHERE name = 'PyTorch'
    )
)
ORDER BY id;

-- 3. Resumes that have at least one recommendation with match_score >= 60
SELECT id, original_filename, uploaded_at
FROM portal_resume
WHERE id IN (
    SELECT DISTINCT resume_id
    FROM portal_recommendation
    WHERE match_score >= 60.0
)
ORDER BY uploaded_at DESC;
