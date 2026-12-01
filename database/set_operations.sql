-- Set Operations Demonstration Script (SQLite: UNION, UNION ALL, INTERSECT, EXCEPT)

-- 1. UNION: Distinct job IDs requiring Python OR PyTorch
SELECT job_id FROM portal_jobskill
WHERE skill_id = (SELECT id FROM portal_skill WHERE name = 'Python')
UNION
SELECT job_id FROM portal_jobskill
WHERE skill_id = (SELECT id FROM portal_skill WHERE name = 'PyTorch')
ORDER BY job_id;

-- 2. UNION ALL: Combined list (with duplicates) of jobs requiring SQL or Docker
SELECT job_id FROM portal_jobskill
WHERE skill_id = (SELECT id FROM portal_skill WHERE name = 'SQL')
UNION ALL
SELECT job_id FROM portal_jobskill
WHERE skill_id = (SELECT id FROM portal_skill WHERE name = 'Docker');

-- 3. INTERSECT: Jobs that require BOTH Python AND SQL
SELECT j.id, j.title
FROM portal_job AS j
WHERE j.id IN (
    SELECT job_id FROM portal_jobskill
    WHERE skill_id = (SELECT id FROM portal_skill WHERE name = 'Python')
    INTERSECT
    SELECT job_id FROM portal_jobskill
    WHERE skill_id = (SELECT id FROM portal_skill WHERE name = 'SQL')
)
ORDER BY j.id;

-- 4. EXCEPT: Jobs that require Python EXCEPT those that require SQL
SELECT j.id, j.title
FROM portal_job AS j
WHERE j.id IN (
    SELECT job_id FROM portal_jobskill
    WHERE skill_id = (SELECT id FROM portal_skill WHERE name = 'Python')
    EXCEPT
    SELECT job_id FROM portal_jobskill
    WHERE skill_id = (SELECT id FROM portal_skill WHERE name = 'SQL')
)
ORDER BY j.id;
