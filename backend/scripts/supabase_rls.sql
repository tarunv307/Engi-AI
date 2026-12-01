-- Enable Row Level Security (RLS) on EngiAI 3.0 tables in Supabase PostgreSQL.
-- Prerequisite: tables must already exist (run `alembic upgrade head` first).

ALTER TABLE IF EXISTS alembic_version ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS roles ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS permissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS users ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS projects ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS project_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS equipment ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS document_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS document_pages ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS extracted_parameters ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS parameter_evidence ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS engineering_rules ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS validation_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS validation_issues ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS mds_templates ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS mds_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS mds_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS approval_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS vendors ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS vendor_offers ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS vendor_parameters ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS scoring_profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS comparison_runs ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS compliance_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS deviation_register ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS clarification_questions ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS tbe_reports ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS audit_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS notifications ENABLE ROW LEVEL SECURITY;
ALTER TABLE IF EXISTS processing_jobs ENABLE ROW LEVEL SECURITY;

-- Idempotent organization isolation policies (PostgREST / authenticated JWT)
DROP POLICY IF EXISTS "organizations_isolation" ON organizations;
CREATE POLICY "organizations_isolation" ON organizations
  FOR ALL
  USING (
    auth.role() = 'service_role'
    OR id::text = coalesce(current_setting('request.jwt.claims', true)::json->>'organization_id', '')
  );

DROP POLICY IF EXISTS "users_org_isolation" ON users;
CREATE POLICY "users_org_isolation" ON users
  FOR ALL
  USING (
    auth.role() = 'service_role'
    OR organization_id::text = coalesce(current_setting('request.jwt.claims', true)::json->>'organization_id', '')
  );

DROP POLICY IF EXISTS "projects_org_isolation" ON projects;
CREATE POLICY "projects_org_isolation" ON projects
  FOR ALL
  USING (
    auth.role() = 'service_role'
    OR organization_id::text = coalesce(current_setting('request.jwt.claims', true)::json->>'organization_id', '')
  );

DROP POLICY IF EXISTS "documents_org_isolation" ON documents;
CREATE POLICY "documents_org_isolation" ON documents
  FOR ALL
  USING (
    auth.role() = 'service_role'
    OR project_id IN (
      SELECT id FROM projects
      WHERE organization_id::text = coalesce(current_setting('request.jwt.claims', true)::json->>'organization_id', '')
    )
  );


DROP POLICY IF EXISTS "documents_org_isolation" ON documents;
CREATE POLICY "documents_org_isolation" ON documents
  FOR ALL
  USING (
    auth.role() = 'service_role'
    OR project_id IN (
      SELECT id FROM projects
      WHERE organization_id::text = coalesce(current_setting('request.jwt.claims', true)::json->>'organization_id', '')
    )
  );
