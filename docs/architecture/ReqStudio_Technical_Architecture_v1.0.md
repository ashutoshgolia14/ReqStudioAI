# ReqStudio -- Final Technical Architecture

**Version:** 1.0 (proposed baseline)\
**Architecture approach:** Modular, configurable, AI-enabled,
multi-tenant, cloud-portable web application\
**Initial deployment:** Local machine using Docker Compose\
**Future deployment:** Cloud, private cloud, enterprise on-premise or
air-gapped environments

------------------------------------------------------------------------

## 1. Architectural objectives

The technical architecture shall fulfil the following objectives:

1.  Maintain a reusable Core Platform independent of engineering
    domains.
2.  Support independently activatable Engineering Services.
3.  Support AI Agents without making AI mandatory for core operations.
4.  Support multiple organizations with isolated data and access
    permissions.
5.  Provide organization-level and project-level configuration
    flexibility.
6.  Minimize hardcoded business rules, feature definitions and
    customer-specific behaviour.
7.  Support local deployment initially, with straightforward cloud
    migration.
8.  Allow future technology replacements without changing the complete
    application.
9.  Maintain clear interfaces and ownership between architectural
    layers.
10. Support future commercial licensing and third-party extensions.

## 2. Overall architecture

The architecture retains the previously established four-layer
structure, with additional implementation boundaries.

### Layer 1 -- Core Platform

-   UI / UX Framework
-   Engineering Data Management
-   AI Integration
-   Configuration Management
-   Identity & Access
-   Audit & Versioning
-   API & Integration
-   Files & Notifications

### Layer 2 -- Platform Management

-   Feature Management
-   Service Registry
-   Entitlement Management
-   Workflow Orchestration

### Layer 3A -- AI Agents

-   Agent Registry
-   Runtime
-   Context Manager
-   Prompt Manager
-   Tool Integration
-   Result Validation

### Layer 3B -- Engineering Services

-   Requirements Management
-   Architecture Management
-   Functional Safety
-   Cybersecurity
-   Verification & Validation
-   Traceability

### Layer 4 -- Domain and Knowledge Extensions

-   Industry Packs
-   Standards Packs
-   Protocol Packs
-   Templates
-   Methodologies
-   Third-party Extensions

### Cross-cutting infrastructure

Security, configuration, logging, monitoring, persistence and event
management support all layers.

The four architectural layers retain their logical independence. The
initial deployment will use a modular monolith for the application
backend, with separate infrastructure containers and background workers
where appropriate.

## 3. Technology stack

  Component              Selected technology
  ---------------------- --------------------------
  Frontend               React + TypeScript
  Frontend build         Vite
  UI components          shadcn/ui + Tailwind CSS
  State management       Zustand
  API state              TanStack Query
  Rich-text editor       TipTap
  Engineering diagrams   React Flow
  Backend                Python + FastAPI
  Validation             Pydantic
  ORM                    SQLAlchemy 2.x
  Database migrations    Alembic
  Primary database       PostgreSQL
  Vector search          pgvector
  Cache                  Redis
  Background jobs        Celery
  Authentication         Keycloak
  Authorization          ReqStudio RBAC
  AI model gateway       LiteLLM
  AI Agent framework     LangGraph
  Object storage         MinIO / S3-compatible
  Reverse proxy          Nginx
  Containerization       Docker
  Initial deployment     Docker Compose
  CI/CD                  GitHub Actions
  Monitoring             Prometheus + Grafana

**Technology independence rule:** Frameworks such as LangGraph and
LiteLLM shall be accessed through ReqStudio-owned interfaces. No
Engineering Service shall depend directly on their APIs.

## 4. Configuration-first design philosophy

This is a mandatory architectural principle.

> If a behaviour, rule, feature, workflow, permission, integration or
> organizational preference can reasonably be represented through
> configuration, it should not be hardcoded into the Core Platform.

Configuration shall simplify the Core, support customer flexibility and
allow future extensions without modifying existing business logic.

However, configuration must not become a substitute for application
code. Complex algorithms, security enforcement and fundamental business
invariants shall remain implemented and tested in code.

### 4.1 Configuration hierarchy

1.  **Platform defaults:** Global defaults and supported capabilities.
2.  **Organization configuration:** Organization-specific policies and
    preferences.
3.  **Project configuration:** Project-specific engineering rules and
    settings.
4.  **Service configuration:** Engineering service behaviour.
5.  **Agent and model configuration:** AI provider, model, prompt and
    execution settings.
6.  **Environment configuration:** Local, staging, production and
    deployment settings.

The effective configuration shall be calculated using defined precedence
rules.

Recommended precedence:

1.  Platform defaults.
2.  Organization overrides.
3.  Project overrides.
4.  Service-specific overrides.
5.  Explicit execution-level parameters, where permitted.

Environment configuration is handled separately because deployment
secrets and infrastructure settings must not be overridden by an
organization or project.

### 4.2 Configuration technology

-   YAML for human-readable configuration files and extension
    definitions.
-   PostgreSQL JSONB for organization and project configuration.
-   Pydantic for schema validation.
-   Environment variables for deployment-specific overrides and secrets
    references.
-   Versioned configuration schemas.
-   Configuration change history and audit logging.

### 4.3 What should be configurable?

  -----------------------------------------------------------------------
  Configuration area                  Examples
  ----------------------------------- -----------------------------------
  UI/UX                               Enabled modules, navigation,
                                      dashboard layout

  Organization                        Naming conventions, organization
                                      policies

  Project                             Project templates, lifecycle
                                      settings

  Engineering                         Requirement attributes, artifact
                                      types, status workflows

  Access control                      Role definitions and permission
                                      mappings

  AI                                  Providers, models, prompts, agent
                                      availability

  Standards                           Applicable standards packs and
                                      rules

  Validation                          Mandatory fields, quality gates,
                                      checks

  Traceability                        Allowed relationship types and
                                      rules

  Notifications                       Events, recipients and notification
                                      policies

  Storage                             Retention policies and file-size
                                      limits

  Integrations                        External APIs and provider settings

  Licensing                           Feature availability and service
                                      entitlements
  -----------------------------------------------------------------------

For example, an organization should be able to define its own
requirement types, custom attributes, workflow states and approval
policies without requiring changes to Core Platform code.

### 4.4 Configuration governance

Configuration definitions shall support:

-   Unique configuration identifiers.
-   Schema and configuration versions.
-   Validation before activation.
-   Default values.
-   Organization and project overrides.
-   Audit history.
-   Import/export.
-   Safe rollback.
-   Compatibility checks.

Configuration changes that affect active engineering baselines shall
have appropriate approval and impact-control mechanisms.

## 5. Organization and project management

ReqStudio shall support a multi-tenant organizational model.

### 5.1 Entity hierarchy

``` text
ReqStudio Platform
    |
    +-- Organization A
    |      |
    |      +-- Organization Users
    |      +-- Organization Roles
    |      +-- Organization Configuration
    |      |
    |      +-- Project A1
    |      |      +-- Project Members
    |      |      +-- Project Roles
    |      |      +-- Engineering Data
    |      |
    |      +-- Project A2
    |
    +-- Organization B
           |
           +-- Project B1
```

### 5.2 Organization roles

  Role     Responsibilities
  -------- ----------------------------------------
  Owner    Complete organization administration
  Admin    Manage users, projects and settings
  Member   Access permitted projects
  Viewer   Read-only access to permitted projects

### 5.3 Project roles

  Role              Responsibilities
  ----------------- -----------------------------------------
  Project Owner     Full project administration
  Project Manager   Manage project and team
  Engineer          Create and modify engineering artifacts
  Reviewer          Review and comment
  Viewer            Read-only access

The platform shall support custom roles through configurable permission
mappings.

### 5.4 Access-control architecture

-   Keycloak handles authentication.
-   ReqStudio handles organization and project authorization.
-   PostgreSQL stores membership and permission information.
-   Backend APIs enforce all access decisions.
-   Every organization-owned resource must have enforceable tenant
    ownership.
-   Cross-organization access shall be denied by default.

The permission model shall use role-based access control initially, with
resource-level permissions and policy extensions available for future
requirements.

## 6. Core Platform -- Technical module design

### 6.1 UI/UX Framework

**Technology:** React + TypeScript.

Responsibilities:

-   Application shell.
-   Authentication interface.
-   Organization selection.
-   Project workspace selection.
-   Navigation and dashboards.
-   Reusable UI components.
-   Engineering editors.
-   Configuration screens.
-   Service-specific UI integration.

The frontend shall obtain enabled services, available actions,
navigation definitions and UI configuration through platform APIs.

It should not hardcode the availability of organization-specific
features.

### 6.2 Engineering Data Management

**Technology:** PostgreSQL + SQLAlchemy.

Responsibilities:

-   Engineering artifact storage.
-   Artifact relationships.
-   Artifact lifecycle.
-   Version management.
-   Data access APIs.
-   Search and retrieval.
-   Traceability.
-   Change history.

The data model shall support a common artifact foundation with
service-owned domain models.

We should avoid two extremes:

-   A completely rigid schema that makes new engineering domains
    expensive.
-   An entirely generic JSON-based model that makes validation and
    traceability difficult.

A hybrid relational and JSONB approach is recommended.

### 6.3 AI Integration

**Technology:** LiteLLM + ReqStudio AI Integration APIs.

Responsibilities:

-   AI provider connectivity.
-   Model selection.
-   Authentication and credentials.
-   Token and cost tracking.
-   Request and response handling.
-   Provider-independent interfaces.
-   AI execution configuration.

The AI integration module shall not contain engineering-specific
business logic.

### 6.4 Configuration Management

**Technology:** Pydantic + YAML + PostgreSQL JSONB.

Responsibilities:

-   Configuration schema registry.
-   Configuration validation.
-   Configuration resolution.
-   Configuration inheritance.
-   Versioning.
-   Import/export.
-   Change tracking.

Configuration access shall be provided through a common Core API rather
than direct configuration database queries from individual services.

## 7. AI Agent Layer

**Technology:** LangGraph initially, behind a ReqStudio Agent Runtime
interface.

Modules:

1.  Agent Registry.
2.  Agent Runtime.
3.  Agent Orchestrator.
4.  Context Manager.
5.  Prompt Manager.
6.  Tool Integration.
7.  Execution Manager.
8.  Result Manager.

Each agent shall have a configurable definition containing:

-   Agent identifier.
-   Agent version.
-   Description.
-   Supported operations.
-   Required inputs.
-   Expected output schema.
-   Model requirements.
-   Available tools.
-   Execution limits.
-   Applicable services.
-   Validation rules.

Agents shall never directly access or modify database tables.

All engineering data access shall go through authorized service APIs.

## 8. Engineering Services Layer

Initial services:

  -----------------------------------------------------------------------
  Service                             Responsibility
  ----------------------------------- -----------------------------------
  Requirements Management             Requirement creation, management
                                      and validation

  Architecture Management             System and software architecture

  Functional Safety                   Safety lifecycle engineering

  Cybersecurity                       TARA and cybersecurity engineering

  Verification & Validation           Test planning and verification

  Traceability                        Relationships and impact analysis
  -----------------------------------------------------------------------

Every service shall:

-   Have independent functional ownership.
-   Expose documented interfaces.
-   Define its own artifact models and business rules.
-   Use the Core Platform.
-   Support configuration-driven behaviour.
-   Work without AI wherever possible.
-   Declare service dependencies.
-   Support activation and deactivation.
-   Preserve data when deactivated.

## 9. Platform Management Layer

### Feature and Service Management

-   Service activation/deactivation.
-   Feature flags.
-   Project-specific availability.
-   Dependency management.

### Entitlement Management

-   Organization licensing.
-   Project licensing.
-   Feature-based licensing.
-   Usage limits.

### Service Registry

-   Service identifiers.
-   Service versions.
-   Service capabilities.
-   Dependencies.
-   Compatibility definitions.

### Workflow Orchestration

-   Multi-step execution.
-   Service-to-service coordination.
-   AI workflow execution.
-   Execution tracking.

The service registry and feature definitions should be
configuration-driven.

## 10. Repository and source-code structure

Recommended monorepo:

``` text
ReqStudio/
│
├── frontend/
│   └── src/
│       ├── app/
│       ├── components/
│       ├── modules/
│       ├── services/
│       └── shared/
│
├── backend/
│   ├── core/
│   │   ├── ui_api/
│   │   ├── engineering_data/
│   │   ├── ai_integration/
│   │   ├── configuration/
│   │   ├── identity/
│   │   ├── authorization/
│   │   ├── audit/
│   │   └── storage/
│   │
│   ├── platform/
│   │   ├── service_registry/
│   │   ├── feature_management/
│   │   ├── entitlement/
│   │   └── orchestration/
│   │
│   ├── agents/
│   │   ├── registry/
│   │   ├── runtime/
│   │   ├── context/
│   │   ├── prompts/
│   │   └── execution/
│   │
│   ├── services/
│   │   ├── requirements/
│   │   ├── architecture/
│   │   ├── functional_safety/
│   │   ├── cybersecurity/
│   │   └── verification/
│   │
│   └── shared/
│
├── config/
│   ├── platform/
│   ├── services/
│   ├── agents/
│   ├── schemas/
│   └── environments/
│
├── infrastructure/
│   ├── docker/
│   ├── nginx/
│   └── monitoring/
│
├── database/
│   ├── migrations/
│   └── seeds/
│
├── tests/
│   ├── unit/
│   ├── integration/
│   └── system/
│
├── docs/
│
├── docker-compose.yml
├── .env.example
└── README.md
```

The structure represents logical module ownership. It does not imply
that every module must become an independent microservice.

## 11. Deployment architecture

### 11.1 Initial deployment

All application components shall run locally through Docker Compose.

  Container   Responsibility
  ----------- -----------------------------------
  nginx       Web entry point and reverse proxy
  frontend    React production build
  backend     FastAPI application
  worker      Background execution
  postgres    Primary database
  redis       Cache and job broker
  keycloak    Identity management
  minio       Object storage

LiteLLM and AI providers can initially be accessed through the backend
integration layer; they need not all run as separate containers.

### 11.2 Deployment principles

-   Persistent data must use Docker volumes.
-   No application data should depend on temporary container storage.
-   Secrets must not be committed to Git.
-   Database migrations must be automated and version-controlled.
-   Database and object-storage backups must be supported.
-   Production frontend assets shall be served through Nginx.
-   Vite shall primarily be used as the development build server.
-   Local and production configuration must remain separate.

### 11.3 Future migration

The same application containers and deployment definitions should be
usable on a Linux VPS, cloud VM or enterprise server.

Only infrastructure-specific configuration, external services and
storage endpoints should need adjustment.

## 12. Security and data governance

Mandatory requirements:

1.  Organization-level data isolation.
2.  Project-level authorization.
3.  Secure authentication.
4.  Backend permission enforcement.
5.  Audit logging for critical operations.
6.  Secure handling of AI credentials.
7.  Protection against unauthorized cross-tenant queries.
8.  Data backup and recovery.
9.  Configurable retention policies.
10. Human approval of AI-generated engineering baselines.

PostgreSQL Row-Level Security should be evaluated as defence in depth
alongside application-level authorization.

## 13. Technology and implementation boundaries

The following rules are mandatory to avoid technology lock-in:

  Area                    Architectural rule
  ----------------------- ----------------------------------------------------
  AI framework            Access through ReqStudio Agent Runtime
  AI providers            Access through ReqStudio AI Integration
  Database                Access through repositories and service interfaces
  File storage            Use provider-independent storage interface
  Authentication          Use OIDC-compatible identity integration
  Authorization           Maintain ReqStudio-owned RBAC
  Configuration           Access through Configuration Manager
  Background jobs         Use defined task interfaces
  External integrations   Use integration adapters
  Deployment              Avoid infrastructure-specific application logic

## 14. Implementation phases

  Phase     Scope
  --------- ------------------------------------------------------
  Phase 1   Core Platform foundation and local deployment
  Phase 2   Organization, user and project management
  Phase 3   Configuration management and service registry
  Phase 4   Engineering Data Management
  Phase 5   AI Integration and Agent Runtime
  Phase 6   First Engineering Service -- Requirements Management
  Phase 7   Additional Engineering Services
  Phase 8   Deployment hardening and cloud migration readiness

Each phase shall have defined entry and exit criteria.

## 15. Architectural decisions and status

  -----------------------------------------------------------------------
  Decision                Selected approach       Status
  ----------------------- ----------------------- -----------------------
  Product architecture    Four-layer architecture Frozen

  Backend architecture    Modular monolith        Frozen for initial
                                                  implementation

  Frontend                React + TypeScript      Proposed baseline

  Backend                 Python + FastAPI        Proposed baseline

  Database                PostgreSQL              Proposed baseline

  Authentication          Keycloak                Proposed baseline

  Authorization           ReqStudio RBAC          Frozen concept

  Tenant model            Multi-tenant-ready      Frozen concept

  AI gateway              LiteLLM                 Proposed baseline

  Agent framework         LangGraph               Proposed baseline

  Configuration           Config-first,           Frozen principle
                          hierarchical            

  Initial deployment      Local Docker Compose    Frozen

  Future deployment       Cloud/on-premise        Frozen principle
                          portable                

  Source control          Git monorepo            Proposed baseline
  -----------------------------------------------------------------------

Technology versions shall be pinned in dependency manifests and
container definitions at implementation time.

## 16. Final architectural principles

The following principles govern all future development:

1.  **Config before code:** Prefer configuration for variable behaviour.
2.  **Core independence:** Core functionality must not depend on
    optional Engineering Services or AI.
3.  **Tenant isolation:** Organization data must remain isolated.
4.  **Service independence:** Engineering Services own their domain
    logic.
5.  **AI independence:** AI shall remain optional.
6.  **Provider independence:** External technologies shall be
    replaceable through adapters.
7.  **Cloud portability:** No hard dependency on a particular hosting
    provider.
8.  **Data continuity:** Deactivation must not delete engineering data.
9.  **Human control:** Engineering baselines require appropriate human
    approval.
10. **Security by design:** Authorization and tenant isolation must be
    enforced at the backend.
11. **Extensibility:** New services and extensions should not require
    redesigning the Core.
12. **Controlled configuration:** Configurations must be validated,
    versioned and auditable.

## 17. Additional implementation recommendations

Four areas deserve particular attention before implementation:

-   **Configurable engineering schemas:** Allow organizations to define
    additional requirement attributes and artifact types, while
    retaining a common underlying data model.
-   **Configurable workflows:** Let organizations define their own
    approval states, review sequences and quality gates.
-   **Configurable permissions:** Allow custom roles and permission
    mappings without modifying authorization code.
-   **Configuration versioning:** Every project should be able to
    identify which configuration version governed its engineering
    artifacts and workflows.

These will have a significant impact on ReqStudio's long-term
flexibility.

## 18. Architecture baseline and freeze status

This document defines the proposed **ReqStudio Technical Architecture
v1.0**, extending the previously established Architecture Plan v0.1.

The architectural principles and deployment direction are the baseline
for future development. Exact library versions, detailed database schema
and individual API contracts will be finalized during implementation
design.

**Next step:** Establish the Core Platform's detailed module
specifications, database entity model and configuration schema before
beginning implementation.
