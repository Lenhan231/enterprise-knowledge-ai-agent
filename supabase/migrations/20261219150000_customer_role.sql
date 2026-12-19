-- Adds the "customer" document role: may sign in, see the library and ask questions about documents shared with it.
ALTER TABLE private.role_permission_grants DROP CONSTRAINT IF EXISTS role_permission_grants_role_check;
ALTER TABLE private.role_permission_grants ADD CONSTRAINT role_permission_grants_role_check CHECK (role IN (
    'employee', 'finance_analyst', 'sustainability_analyst', 'procurement', 'operations', 'legal_compliance',
    'executive', 'admin', 'document_uploader', 'document_processing_owner', 'customer'));
INSERT INTO private.role_permission_grants (role, permission) VALUES
    ('customer', 'view_corpus'), ('customer', 'ask_documents')
ON CONFLICT DO NOTHING;
