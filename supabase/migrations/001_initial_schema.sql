-- ============================================================
-- Dataloom Initial Database Schema (PostgreSQL / Supabase)
-- ============================================================
-- Run this file in your Supabase Dashboard -> SQL Editor.
-- Every user-owned table enables Row Level Security (RLS) so
-- users can ONLY read, modify, or delete their own records.

-- Enable UUID generation helper (already available in Supabase)
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- ============================================================
-- Shared trigger function to automatically maintain updated_at
-- ============================================================
CREATE OR REPLACE FUNCTION public.set_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$;

-- ============================================================
-- 1. PROFILES (1-to-1 with Supabase auth.users)
-- ============================================================
CREATE TABLE IF NOT EXISTS public.profiles (
    id UUID PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email TEXT,
    display_name TEXT,
    retention_days INTEGER NOT NULL DEFAULT 90 CHECK (retention_days >= 1 AND retention_days <= 3650),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TRIGGER trg_profiles_updated_at
    BEFORE UPDATE ON public.profiles
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Automatically create a profile row whenever a new user signs up
CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public
AS $$
BEGIN
    INSERT INTO public.profiles (id, email, display_name)
    VALUES (
        NEW.id,
        NEW.email,
        COALESCE(NEW.raw_user_meta_data ->> 'display_name', split_part(NEW.email, '@', 1))
    )
    ON CONFLICT (id) DO NOTHING;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
    AFTER INSERT ON auth.users
    FOR EACH ROW EXECUTE FUNCTION public.handle_new_user();

ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;

CREATE POLICY "profiles_select_own"
    ON public.profiles FOR SELECT
    USING (auth.uid() = id);

CREATE POLICY "profiles_insert_own"
    ON public.profiles FOR INSERT
    WITH CHECK (auth.uid() = id);

CREATE POLICY "profiles_update_own"
    ON public.profiles FOR UPDATE
    USING (auth.uid() = id)
    WITH CHECK (auth.uid() = id);

CREATE POLICY "profiles_delete_own"
    ON public.profiles FOR DELETE
    USING (auth.uid() = id);

-- ============================================================
-- 2. RESEARCH TASKS (tracks autonomous research runs)
-- ============================================================
CREATE TABLE IF NOT EXISTS public.research_tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    domain TEXT NOT NULL,
    start_url TEXT NOT NULL,
    objective TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'planning'
        CHECK (status IN ('planning', 'awaiting_approval', 'running', 'paused', 'completed', 'stopped', 'failed')),
    research_plan JSONB NOT NULL DEFAULT '{}'::jsonb,
    schema_def JSONB NOT NULL DEFAULT '{}'::jsonb,
    limits JSONB NOT NULL DEFAULT '{"max_pages": 25, "max_duration_seconds": 300}'::jsonb,
    stats JSONB NOT NULL DEFAULT '{"pages_visited": 0, "relevant_found": 0, "records_extracted": 0, "pages_skipped": 0, "pages_failed": 0}'::jsonb,
    error_log JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_research_tasks_user_created
    ON public.research_tasks (user_id, created_at DESC);

CREATE TRIGGER trg_research_tasks_updated_at
    BEFORE UPDATE ON public.research_tasks
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.research_tasks ENABLE ROW LEVEL SECURITY;

CREATE POLICY "research_tasks_all_own"
    ON public.research_tasks FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- ============================================================
-- 3. TASK PAGES (per-page audit log & failed-page retry queue)
-- ============================================================
CREATE TABLE IF NOT EXISTS public.task_pages (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES public.research_tasks(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    url TEXT NOT NULL,
    canonical_url TEXT NOT NULL,
    page_type TEXT NOT NULL DEFAULT 'unknown'
        CHECK (page_type IN ('home', 'search', 'listing', 'detail', 'pagination', 'unknown')),
    status TEXT NOT NULL DEFAULT 'queued'
        CHECK (status IN ('queued', 'visited', 'skipped', 'failed', 'blocked')),
    relevance_reason TEXT,
    error_message TEXT,
    visited_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_task_pages_task_status
    ON public.task_pages (task_id, status);

CREATE UNIQUE INDEX IF NOT EXISTS idx_task_pages_task_canonical
    ON public.task_pages (task_id, canonical_url);

ALTER TABLE public.task_pages ENABLE ROW LEVEL SECURITY;

CREATE POLICY "task_pages_all_own"
    ON public.task_pages FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- ============================================================
-- 4. DATASETS (structured collection owned by a user)
-- ============================================================
CREATE TABLE IF NOT EXISTS public.datasets (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    task_id UUID REFERENCES public.research_tasks(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    description TEXT,
    domain TEXT,
    schema_def JSONB NOT NULL DEFAULT '{}'::jsonb,
    sheets_config JSONB NOT NULL DEFAULT '[]'::jsonb,
    record_count INTEGER NOT NULL DEFAULT 0 CHECK (record_count >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_datasets_user_updated
    ON public.datasets (user_id, updated_at DESC);

CREATE TRIGGER trg_datasets_updated_at
    BEFORE UPDATE ON public.datasets
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.datasets ENABLE ROW LEVEL SECURITY;

CREATE POLICY "datasets_all_own"
    ON public.datasets FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- ============================================================
-- 5. DATASET RECORDS (flexible JSONB rows with provenance)
-- ============================================================
CREATE TABLE IF NOT EXISTS public.dataset_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    sheet_name TEXT NOT NULL DEFAULT 'Results',
    entity_key TEXT NOT NULL,
    data JSONB NOT NULL DEFAULT '{}'::jsonb,
    raw_data JSONB NOT NULL DEFAULT '{}'::jsonb,
    source_urls TEXT[] NOT NULL DEFAULT ARRAY[]::TEXT[],
    validation_flags JSONB NOT NULL DEFAULT '[]'::jsonb,
    extracted_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_dataset_records_dataset_sheet
    ON public.dataset_records (dataset_id, sheet_name);

CREATE UNIQUE INDEX IF NOT EXISTS idx_dataset_records_dedupe
    ON public.dataset_records (dataset_id, sheet_name, entity_key);

CREATE TRIGGER trg_dataset_records_updated_at
    BEFORE UPDATE ON public.dataset_records
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.dataset_records ENABLE ROW LEVEL SECURITY;

CREATE POLICY "dataset_records_all_own"
    ON public.dataset_records FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- ============================================================
-- 6. EXPORTS (history of generated .xlsx / .csv / .json files)
-- ============================================================
CREATE TABLE IF NOT EXISTS public.exports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    dataset_id UUID NOT NULL REFERENCES public.datasets(id) ON DELETE CASCADE,
    format TEXT NOT NULL CHECK (format IN ('xlsx', 'csv', 'json')),
    filename TEXT NOT NULL,
    file_size_bytes BIGINT,
    storage_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_exports_user_created
    ON public.exports (user_id, created_at DESC);

ALTER TABLE public.exports ENABLE ROW LEVEL SECURITY;

CREATE POLICY "exports_all_own"
    ON public.exports FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);

-- ============================================================
-- 7. TEMPLATES (optional user-saved reusable instructions/schemas)
-- ============================================================
CREATE TABLE IF NOT EXISTS public.templates (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    name TEXT NOT NULL,
    description TEXT,
    objective_template TEXT NOT NULL,
    schema_def JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_templates_user_updated
    ON public.templates (user_id, updated_at DESC);

CREATE TRIGGER trg_templates_updated_at
    BEFORE UPDATE ON public.templates
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

ALTER TABLE public.templates ENABLE ROW LEVEL SECURITY;

CREATE POLICY "templates_all_own"
    ON public.templates FOR ALL
    USING (auth.uid() = user_id)
    WITH CHECK (auth.uid() = user_id);
