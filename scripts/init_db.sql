-- FP&A Platform Database Initialization
-- Enables pgvector extension for AI embeddings

CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "vector";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";  -- for fuzzy text search on COA names

-- Create schema for better organization (optional)
-- All tables use public schema for simplicity in MVP

-- Performance indexes added by SQLAlchemy models
-- Additional custom indexes below:

-- Trigram index for fuzzy COA name matching (used in AI mapping suggestions)
-- Created after tables exist via Alembic migration
