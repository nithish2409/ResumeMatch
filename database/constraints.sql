-- Integrity Constraints Demonstration Script (SQLite)
-- Demonstrates Primary Key, Foreign Key, UNIQUE, NOT NULL, CHECK, and Composite Uniqueness.

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS demo_enrollments;
DROP TABLE IF EXISTS demo_students;

CREATE TABLE demo_students (
    student_id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    gpa REAL NOT NULL CHECK (gpa >= 0.0 AND gpa <= 10.0)
);

CREATE TABLE demo_enrollments (
    enrollment_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    course_code TEXT NOT NULL,
    FOREIGN KEY (student_id) REFERENCES demo_students (student_id) ON DELETE CASCADE,
    CONSTRAINT uq_student_course UNIQUE (student_id, course_code)
);

-- Valid insert
INSERT INTO demo_students (username, gpa) VALUES ('msc_student_1', 8.9);
INSERT INTO demo_enrollments (student_id, course_code) VALUES (1, 'DS501');

-- Inspect actual SQLite CHECK constraint on portal_recommendation
SELECT sql
FROM sqlite_master
WHERE type = 'table' AND name = 'portal_recommendation';

DROP TABLE demo_enrollments;
DROP TABLE demo_students;
