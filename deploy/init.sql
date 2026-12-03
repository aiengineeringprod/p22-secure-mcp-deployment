-- P22 schema. Idempotent: safe to run on every start.
create table if not exists tickets (
  ticket_id text primary key,
  tenant_id text not null,
  title text not null,
  status text not null check (status in ('open', 'closed')),
  priority text not null check (priority in ('low', 'normal', 'high')),
  body text not null,
  opened_at timestamptz not null default now(),
  closed_at timestamptz
);
create index if not exists tickets_tenant_status_idx on tickets (tenant_id, status);

create table if not exists idempotency_records (
  tenant_id text not null,
  idempotency_key text not null,
  request_hash text not null,
  response jsonb not null,
  created_at timestamptz not null default now(),
  primary key (tenant_id, idempotency_key)
);

create table if not exists audit_events (
  id bigserial primary key,
  tenant_id text,
  subject_hash text not null,
  request_id text not null,
  tool text not null,
  stage text not null,
  decision text not null,
  code text,
  policy_version text not null,
  created_at timestamptz not null default now()
);
create index if not exists audit_events_tenant_idx on audit_events (tenant_id, id desc);
