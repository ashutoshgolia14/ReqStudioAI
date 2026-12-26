# ADR-0002: Configuration-first platform design

- **Status:** Accepted principle in architecture baseline
- **Context:** Organizations and projects need different workflows, engineering schemas, permissions, integrations and service availability.
- **Decision:** Represent variable behavior as validated, versioned configuration wherever reasonable. Keep security enforcement, complex algorithms and fundamental invariants in code.
- **Consequences:** Configuration schemas and precedence must be explicit, auditable and backward-compatible. Environment secrets remain outside tenant-overridable configuration.
- **Source:** ReqStudio Technical Architecture v1.0, Section 4.