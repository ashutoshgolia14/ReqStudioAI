# AI Agent Configuration and Registry Design

**Artifact ID:** RS-AI-02  
**Version:** 0.1  
**Status:** Draft — proposed design for review  
**Related:** RS-AI-01 AI Agent Execution Architecture v0.1; ReqStudio Technical Architecture v1.0

## 1. Purpose

This document defines how ReqStudio will represent and resolve the reusable execution hierarchy:

**Service Pack → Process Area → Task → Agent Execution**

The hierarchy and its relationships shall be defined through version-controlled YAML configuration files. Core code shall implement generic loading, validation, registry, compatibility and execution mechanisms. It shall not contain Automotive, Aerospace, Medical Device or other Service Pack-specific compositions.

This is an application of the configuration-first principle in the Technical Architecture. Configuration does not replace code for security enforcement, workflow execution semantics, validation algorithms or other fundamental invariants.

## 2. Design principles

1. **Configuration defines catalogue content.** Service Packs, Process Areas, Tasks, Agents, workflows, standards references and reusable execution profiles are declarative definitions.
2. **Code provides generic mechanisms.** Registry and orchestration code interprets validated definitions without branching on industry or Service Pack IDs.
3. **Reference, do not duplicate.** Reusable components are referenced by stable ID and exact version. A Service Pack does not copy Task or Agent definitions.
4. **Independent versioning.** Each definition has its own version and lifecycle. A published Service Pack pins exact compatible component versions.
5. **Deterministic resolution.** An execution resolves all references once and records a lock/snapshot of the resolved definition versions.
6. **Safe extension.** New Service Packs and compatible definitions can be added through configuration packages without changing core code.
7. **Governed overrides.** Overrides are explicit, schema-validated and limited to declared extension points. They cannot alter security boundaries or silently replace pinned component versions.
8. **Separation of catalogue and tenant settings.** Versioned engineering catalogue files are separate from organization/project runtime configuration and deployment secrets.

## 3. Configuration ownership and storage

| Configuration category | Source of truth | Examples |
|---|---|---|
| Engineering catalogue definitions | Version-controlled YAML files, loaded into registries | Service Packs, Process Areas, Tasks, Agents, workflows |
| Catalogue schemas | Version-controlled schema/code definitions | Pydantic models and schema versions |
| Organization settings | Core Configuration persistence (PostgreSQL JSONB) | Enabled packs, allowed model profiles, organization policies |
| Project settings | Core Configuration persistence (PostgreSQL JSONB) | Selected pack/version, project execution profile, quality thresholds |
| Execution parameters | Validated request and resolved configuration snapshot | Requested Task, approved parameter overrides |
| Deployment configuration/secrets | Environment and secret-management layer | Provider credentials, filesystem paths, infrastructure endpoints |

YAML is the authoring and distribution format for catalogue content. PostgreSQL may store published catalogue snapshots and activation metadata for runtime availability, but the source package remains version-controlled and immutable after publication. Organization and project overrides are not written back into shared catalogue definitions.

Secrets, API keys and credentials must never appear in YAML catalogue files.

## 4. Catalogue repository layout

Recommended repository layout:

```text
config/
  schemas/
    service-pack.schema.yaml
    process-area.schema.yaml
    task.schema.yaml
    agent.schema.yaml
    workflow.schema.yaml
  catalogue/
    service-packs/
      automotive/
        service-pack.yaml
        profiles/
          default.yaml
      aerospace/
        service-pack.yaml
      medical-device/
        service-pack.yaml
    process-areas/
      requirements/
        requirement-quality/
          process-area.yaml
    tasks/
      requirements/
        requirement-quality-assessment/
          task.yaml
    agents/
      requirements/
        clarity-agent/
          agent.yaml
          instructions.md
        traceability-agent/
          agent.yaml
          instructions.md
        consistency-agent/
          agent.yaml
          instructions.md
        findings-consolidator/
          agent.yaml
          instructions.md
    workflows/
      requirements/
        requirement-quality-assessment/
          workflow.yaml
```

The layout is organizational only. Registry identity and references are determined by declared IDs, not by directory names. Components may be moved without changing identity, provided packaging manifests and references remain valid.

A future third-party package may provide its own catalogue root and publisher namespace. Loading an external package must use the same validation and trust checks as a built-in package.

## 5. Definition identity and versioning

Every definition shall contain:
- globally unique, stable `id` (publisher namespace recommended, e.g. `reqstudio.task.requirements.quality_assessment`);
- human-readable `name` and `description`;
- `version` using Semantic Versioning;
- `schema_version` identifying the configuration contract;
- `status` (draft, published, deprecated);
- `publisher` / ownership metadata;
- optional tags and compatibility metadata.

A published version is immutable. A change creates a new version. File edits to a published version must fail catalogue validation or publication checks.

References use exact versions in published Service Pack compositions. Ranges may be used while authoring a draft, but publication resolves them to exact versions and records the resolved versions. No floating/latest reference is permitted in a released pack.

## 6. Relationship model

The relationships are explicit references, not hardcoded ownership:

- Service Pack references one or more Process Area versions and may declare pack-level execution profiles and standards references.
- Process Area references one or more Task versions.
- Task references one Workflow version and declares its input/output and acceptance contracts.
- Workflow references Agent versions and generic workflow-node types.
- Agent definitions declare their capabilities, schemas, instruction assets, tool requirements and model capability requirements.
- A workflow may reference the same Agent from multiple Tasks and Service Packs.
- A Task or Process Area may be reused by multiple Service Packs where compatibility rules are satisfied.

An Agent is not nested inside a Task definition. The workflow is the composition point for one or more Agent invocations.

## 7. Illustrative YAML contracts

The following examples show the intended shape; they are not a complete published Service Pack.

### 7.1 Service Pack

```yaml
schema_version: "1.0"
kind: service_pack
id: "reqstudio.service_pack.automotive"
name: "Automotive Engineering"
version: "0.1.0"
status: draft
publisher: "reqstudio"
domain: automotive

standards:
  - id: "automotive.spice"
    edition: "4.0"
    content_mode: reference_only

process_areas:
  - id: "reqstudio.process_area.requirements.quality"
    version: "1.0.0"

execution_profile:
  id: "automotive.default"
  model_policy_ref: "reqstudio.model_policy.enterprise"
  quality_profile_ref: "reqstudio.quality_profile.standard"
  human_gates:
    requirement_mutation: required
```

### 7.2 Process Area

```yaml
schema_version: "1.0"
kind: process_area
id: "reqstudio.process_area.requirements.quality"
name: "Requirements Quality"
version: "1.0.0"
status: published
objectives:
  - "Assess requirement quality and engineering completeness."

tasks:
  - id: "reqstudio.task.requirements.quality_assessment"
    version: "1.0.0"
    required: true
```

### 7.3 Task

```yaml
schema_version: "1.0"
kind: task
id: "reqstudio.task.requirements.quality_assessment"
name: "Requirement Quality Assessment"
version: "1.0.0"
status: published
service: "reqman"
input_schema_ref: "reqstudio.schema.reqman.requirement_revision"
output_schema_ref: "reqstudio.schema.reqman.quality_assessment"
workflow:
  id: "reqstudio.workflow.requirements.quality_assessment"
  version: "1.0.0"
acceptance:
  require_schema_valid_output: true
  require_evidence_references: true
execution_policy:
  timeout_seconds: 900
  max_attempts: 2
  allow_partial_result: true
```

### 7.4 Workflow

```yaml
schema_version: "1.0"
kind: workflow
id: "reqstudio.workflow.requirements.quality_assessment"
name: "Requirement Quality Assessment Workflow"
version: "1.0.0"
status: published
entry_node: "parallel_quality_checks"

nodes:
  - id: "parallel_quality_checks"
    type: parallel
    branches:
      - "clarity"
      - "traceability"
      - "consistency"

  - id: "clarity"
    type: agent
    agent_ref:
      id: "reqstudio.agent.requirements.clarity"
      version: "1.0.0"

  - id: "traceability"
    type: agent
    agent_ref:
      id: "reqstudio.agent.requirements.traceability"
      version: "1.0.0"

  - id: "consistency"
    type: agent
    agent_ref:
      id: "reqstudio.agent.requirements.consistency"
      version: "1.0.0"

  - id: "consolidate"
    type: agent
    agent_ref:
      id: "reqstudio.agent.requirements.findings_consolidator"
      version: "1.0.0"

edges:
  - from: "parallel_quality_checks"
    to: "clarity"
  - from: "parallel_quality_checks"
    to: "traceability"
  - from: "parallel_quality_checks"
    to: "consistency"
  - from: "clarity"
    to: "consolidate"
  - from: "traceability"
    to: "consolidate"
  - from: "consistency"
    to: "consolidate"
```

The final workflow schema shall define unambiguous fan-in semantics and typed branch outputs. The simplified example above illustrates references only.

### 7.5 Agent

```yaml
schema_version: "1.0"
kind: agent
id: "reqstudio.agent.requirements.clarity"
name: "Requirement Clarity Analyst"
version: "1.0.0"
status: published
capabilities:
  - requirement_clarity_analysis
input_schema_ref: "reqstudio.schema.reqman.requirement_revision"
output_schema_ref: "reqstudio.schema.reqman.quality_findings"
instructions:
  asset: "instructions.md"
  version: "1.0.0"
model_requirements:
  capabilities:
    - structured_output
    - reasoning
tool_policy:
  allow:
    - "reqman.requirement.read"
  deny:
    - "database.direct_access"
resource_limits:
  timeout_seconds: 180
  max_output_tokens: 5000
```

Agent definitions specify requirements and permitted capabilities. Actual provider/model selection and credentials are resolved through Core AI Integration and authorized configuration; a catalogue definition cannot supply secrets or grant access.

## 8. Registry responsibilities and interfaces

Registries are generic catalogue services. A registry does not implement domain-specific requirement logic.

| Registry | Responsibilities | Representative operations |
|---|---|---|
| Service Pack Registry | Load, validate, publish, list and resolve pack versions | `get_pack(id, version)`, `list_packs(filters)`, `resolve_pack(id, version)` |
| Process Area Registry | Manage reusable Process Area definitions | `get_process_area(id, version)`, `list_process_areas()` |
| Task Registry | Manage Task contracts and workflow references | `get_task(id, version)`, `validate_task_input(...)` |
| Agent Registry | Manage Agent definitions and capability metadata | `get_agent(id, version)`, `find_agents(capabilities)` |
| Workflow Registry | Manage workflow definitions and graph validation | `get_workflow(id, version)`, `validate_workflow(...)` |
| Catalogue Loader | Discover files, parse YAML, resolve assets and build candidate catalogue | `load_catalogue(root)` |
| Version Resolver | Resolve exact references and compatibility | `resolve_composition(pack_ref)` |

The registry layer shall expose typed Python interfaces internally. API endpoints, if exposed, shall call these interfaces rather than reading YAML directly.

## 9. Validation and publication pipeline

A catalogue package shall pass these stages before activation:

1. Parse YAML safely; reject duplicate keys, invalid encoding and unsupported YAML constructs.
2. Validate each file against its Pydantic schema and declared `schema_version`.
3. Validate stable IDs, versions, uniqueness and asset paths.
4. Resolve every reference and verify exact version availability.
5. Validate compatibility across Service Pack, Process Area, Task, Workflow and Agent definitions.
6. Validate workflow graph: node/edge references, reachability, valid entry/exit, type compatibility, supported node types and bounded loops only.
7. Validate permissions and tool declarations against platform capability registries.
8. Check for missing or disallowed standard content/licensing metadata.
9. Build a deterministic resolved manifest and content hashes.
10. Publish atomically; a failed validation must not partially activate a package.

Invalid definitions must not be silently skipped. Diagnostics shall identify file path, definition ID, field/path and validation reason.

## 10. Reuse and controlled variation

Reuse is achieved by referencing a shared component version. For example, a generic Requirements Quality Process Area may be referenced by Automotive and Aerospace packs if its applicability and compatibility declarations allow it.

Variation shall use explicit profiles and extension points:
- Service Pack profiles may select approved model policies, quality thresholds, templates, standards mappings and human gates.
- Task execution profiles may set permitted timeouts, retry policy and acceptance thresholds within Task-declared bounds.
- Organization/project configuration may select among approved profiles and set allowed overrides.
- Agent-specific prompt/instruction variants must be explicit, versioned assets or Agent versions, not hidden string substitutions.

A profile cannot replace a workflow's Agent references or relax tool permissions unless the definition explicitly declares that field as safely overridable and the caller is authorized. Security, tenant isolation, authorization, output validation and domain-service mutation rules are never tenant-overridable.

Do not introduce implicit inheritance/merge of arbitrary YAML objects. Where composition is needed, use typed references and explicitly declared override fields. This keeps effective behavior understandable and reproducible.

## 11. Runtime resolution and execution snapshot

At Task start, the resolver shall:
1. validate organization/project access and confirm the selected Service Pack is enabled for the project;
2. resolve the exact Service Pack version;
3. resolve the Process Area and Task versions included by that pack;
4. resolve the Task's exact Workflow version;
5. resolve every Agent version referenced by the workflow;
6. resolve allowed organization/project execution profiles and Core AI model policy;
7. validate the request and all effective configuration;
8. create an immutable execution manifest containing resolved IDs, versions, file/content hashes, configuration revision IDs and input artifact revision references.

The execution uses this manifest for its full lifetime. Publishing a newer configuration or Service Pack version must not change a running execution.

## 12. Error handling and lifecycle

- Draft definitions may be incomplete but cannot be activated.
- Published definitions are immutable and may be deprecated, not overwritten.
- Deprecation prevents new resolution according to policy; existing executions and historical evidence remain readable.
- Missing references, version conflicts, schema incompatibility or policy violations block activation/execution.
- A catalogue reload is atomic. The previously active valid catalogue remains available if a new load fails.
- Registry diagnostics are auditable and available to authorized administrators.

## 13. Security and governance

- Catalogue files are treated as configuration data, not executable code.
- YAML loading must be safe; no arbitrary object construction or code execution.
- File assets must resolve inside the package root; reject path traversal and untrusted remote includes.
- Only authorized administrators/publishers can install or publish catalogue packages.
- Every organization/project selection and execution is separately authorized.
- Tool and data access are checked at runtime; catalogue declarations are requests/constraints, not grants.
- Prompt/instruction assets are versioned and treated as untrusted input when combined with engineering data.
- Secrets are external to the catalogue.
- Audit package import, validation, publication, activation, deprecation and execution resolution.

## 14. Implementation sequence

1. Implement Pydantic definition schemas and safe YAML loader.
2. Implement catalogue discovery, asset path checks and duplicate-ID/version checks.
3. Implement generic registries and exact-version reference resolution.
4. Implement Service Pack composition and deterministic execution manifest.
5. Implement workflow graph validation and typed node contracts.
6. Implement registry administration/diagnostic APIs with authorization.
7. Implement Execution Manager and Orchestrator against registry interfaces.
8. Add a small configuration-only sample catalogue and tests.
9. Connect Core AI Integration and Agent Runtime.
10. Deliver the Req Man Requirement Quality Assessment vertical slice using multiple reusable Agents.

## 15. Proposed decisions

| ID | Decision | Proposed default |
|---|---|---|
| AIC-D01 | Authoring format | YAML files for catalogue definitions |
| AIC-D02 | Catalogue storage | Version-controlled packages; optional immutable runtime snapshot |
| AIC-D03 | Relationship composition | Stable IDs and exact-version references; no copied definitions |
| AIC-D04 | Version policy | Semantic versions; exact pins in published Service Packs |
| AIC-D05 | Registry implementation | Generic typed Python registries and Pydantic validation |
| AIC-D06 | Workflow representation | Declarative versioned graph in YAML |
| AIC-D07 | Tenant overrides | PostgreSQL JSONB via Core Configuration, limited to declared safe fields |
| AIC-D08 | Secret handling | Outside catalogue files and tenant configuration |
| AIC-D09 | Invalid configuration | Fail closed; no partial activation or silent skips |
| AIC-D10 | Runtime reproducibility | Immutable resolved manifest for every execution |

These are proposed design decisions and remain subject to review and approval.

## 16. Status and change control

This document is a draft design baseline. It supplements RS-AI-01 and does not claim that the registries, loader, workflow validator or runtime are implemented. Following review, the approved design shall be frozen as a controlled revision. Implementation must preserve the contracts and security constraints defined here.

---

**End of draft design**
