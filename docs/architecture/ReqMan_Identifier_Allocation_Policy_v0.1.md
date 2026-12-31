# Req Man Identifier Allocation Policy v0.1

**Status:** Draft — implementation baseline, not frozen  
**Scope:** Configuration-driven generation of human-readable requirement identifiers.

## 1. Goals

- Allow each project to define its own identifier format without changing Core or Req Man code.
- Preserve immutable requirement UUIDs and the existing project-scoped identifier/alias registry.
- Keep manually supplied identifiers supported.
- Allocate generated identifiers atomically so concurrent requests cannot receive the same sequence value.
- Never reuse an allocated sequence number, including after a failed or deleted operation.

## 2. Policy ownership and precedence

The initial implementation stores an explicit identifier allocation policy per project in Req Man-owned persistence. This is a domain-specific project setting, not a deployment environment variable. A project without a configured policy continues to require a caller-supplied identifier; no implicit naming convention is imposed.

A future shared Config Manager may own the storage and hierarchical resolution of these settings. Req Man will consume a typed resolved policy contract so this storage can be migrated without changing requirement creation semantics.

## 3. Policy fields

- namespace: stable project-local sequence namespace, default requirement.
- prefix: optional literal prefix.
- separator: literal separator between prefix and sequence, default hyphen.
- suffix: optional literal suffix.
- start_at: first sequence value, positive integer.
- padding_width: minimum zero-padding width; values wider than the width are not truncated.
- identifier_type: temporary or permanent, default temporary.
- enabled: whether generated identifiers are enabled for this project/namespace.

The generated identifier concatenates the optional prefix, separator (only when a prefix exists), zero-padded sequence, and optional suffix. No date-based resets, arbitrary expressions, or user-provided format strings are supported in this increment.

## 4. Allocation semantics

- Sequence counters are scoped by (project_id, namespace).
- A database row is locked and incremented in a transaction; allocation is safe across concurrent application workers.
- A generated identifier is registered through the existing identifier registry in the same transaction as requirement creation.
- The unique (project_id, identifier) constraint remains the final collision guard.
- Sequence values are monotonic. Gaps are acceptable; values are never intentionally reused.
- Changing a policy affects future allocations only. Existing identifiers and aliases are never rewritten.
- Changing prefix/suffix does not reset the sequence. A new namespace is required for an independent sequence.
- Manual identifiers remain supported and are checked against project-wide uniqueness.

## 5. API contract

- Read the effective project policy.
- Create or replace a project policy with authorized project-owner/project-manager access.
- Create a requirement with either an explicit primary_identifier or an explicit generate_identifier=true request. These inputs are mutually exclusive.
- The create response returns the allocated primary identifier and its registered identifier type.

## 6. Validation and security

- Validate and normalize all policy fields at the API boundary.
- Reject blank/whitespace-only prefix or suffix when supplied, control characters, excessive lengths, invalid widths, and unsupported identifier types.
- Derive organization/project scope from route and authorization; never trust scope values from the request body.
- Do not allow clients to choose arbitrary SQL sequence names or format expressions.
- Use project role authorization for policy updates and requirement creation.
- Preserve the existing identifier registry unique constraint and map collisions to HTTP 409.

## 7. Verification

Tests must cover formatting, missing policy, disabled policy, manual ID compatibility, identifier type, namespace separation, policy updates, concurrent allocation, collision handling, and tenant/project authorization. PostgreSQL integration tests are required to establish real multi-worker allocation behaviour; SQLite unit tests alone are insufficient.

## 8. Deferred

- Date/time-based or fiscal-year resets.
- Hierarchical organization-to-project policy inheritance through Config Manager.
- Bulk import and migration remapping.
- Automatic temporary-to-permanent promotion.
- Regex/custom expression formats.
- Per-engineering-level counters and multiple identifier classes beyond named namespaces.
