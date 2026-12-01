-- DDL Demonstration Script (SQLite)
-- Uses isolated demonstration tables so application data is not modified.

DROP TABLE IF EXISTS demo_certifications;
DROP TABLE IF EXISTS demo_candidate_profiles;

-- 1. CREATE TABLE with Primary Key, NOT NULL, UNIQUE, DEFAULT, and CHECK constraints
CREATE TABLE demo_candidate_profiles (
    candidate_id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    years_experience INTEGER NOT NULL DEFAULT 0 CHECK (years_experience >= 0),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
);

-- 2. CREATE TABLE with Foreign Key
CREATE TABLE demo_certifications (
    cert_id INTEGER PRIMARY KEY AUTOINCREMENT,
    candidate_id INTEGER NOT NULL,
    cert_name TEXT NOT NULL,
    FOREIGN KEY (candidate_id) REFERENCES demo_candidate_profiles (candidate_id) ON DELETE CASCADE
);

-- 3. ALTER TABLE: Add a new column and rename table
ALTER TABLE demo_candidate_profiles ADD COLUMN target_role TEXT DEFAULT 'Data Scientist';

-- 4. DROP TABLE: Clean up isolated demonstration tables
DROP TABLE demo_certifications;
DROP TABLE demo_candidate_profiles;
