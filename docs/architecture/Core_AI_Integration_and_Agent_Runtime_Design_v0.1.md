# Core AI Integration and Agent Runtime Design

**Artifact ID:** RS-AI-04  
**Version:** 0.1  
**Status:** Draft — implementation baseline for review  
**Related:** ReqStudio Technical Architecture v1.0; RS-AI-01; RS-AI-02; RS-AI-03

## 1. Purpose

Define the provider-independent AI gateway and the first executable Agent Runtime adapter. The existing DAG Orchestrator owns workflow scheduling. The Agent Runtime invokes one configured Agent at a time through the Core AI Integration boundary.

## 2. Component responsibilities

- **Model Profile Configuration:** version-controlled, non-secret YAML profiles identify LiteLLM model IDs, environment-variable names for credentials, timeouts, output-token limits and JSON-mode support.
- **Core AI Gateway:** wraps LiteLLM behind a ReqStudio-owned completion protocol. Provider credentials are resolved from environment variables and are never stored in catalogue YAML or database execution payloads.
- **Agent Runtime:** resolves an Agent's declared model profile, uses immutable instruction text from the execution manifest, constructs a constrained prompt, invokes the gateway and validates that the response is a JSON object.
- **DAG Orchestrator:** remains framework-independent and invokes the Agent Runtime through AgentInvoker. LangGraph is not introduced in this increment because the existing DAG scheduler already implements the workflow graph; adding a second graph runtime would duplicate orchestration responsibility.

## 3. Model selection and configuration

An Agent may declare model_requirements.model_profile. If omitted, the configured default profile is selected. Model profile IDs are deployment configuration, not provider credentials. The profile contains api_key_env and optional api_base_env names; values are read from the worker process environment at invocation time.

The initial profile is an OpenAI-compatible example using openai/gpt-4o-mini. Deployments must set the referenced environment variables and may replace the profile/model without changing Agent or workflow code. The sample profile is illustrative and does not contain credentials.

## 4. Invocation contract

Input to the Agent Runtime:
- exact versioned Agent definition from the persisted run manifest;
- JSON node input and upstream results;
- tenant/project/run execution identifiers;
- immutable instruction snapshot from the run manifest.

Output is one JSON object representing the Agent's domain result.

The runtime does not expose database access or Engineering Service mutation tools. Agent input is treated as untrusted content and is separated from system-level Agent instructions. Provider output is parsed as JSON and rejected if malformed or not an object. The output schema reference is retained in the prompt contract, but full JSON Schema validation is deferred until a governed schema registry is implemented.

## 5. Security

- No API keys or secret values in YAML, source control, Agent definitions or persisted manifests.
- Resolve credentials only from worker environment/secret injection.
- Do not pass raw provider exception text into API-visible execution errors.
- Enforce project scope at execution/context and future tool boundaries; a model prompt is not an authorization mechanism.
- No tools are enabled in this increment. Any future tool must be registered, permission-checked server-side and scoped to the run's organization/project.
- Treat requirement text, files and retrieved context as untrusted data; do not let their content override Agent instructions.

## 6. Reliability and resource controls

Agent-level resource_limits.timeout_seconds and max_output_tokens override profile defaults when valid positive values. Provider errors, missing credentials, malformed JSON and missing instruction snapshots fail the Agent node explicitly. Existing Execution Manager persistence captures node/run failure state.

## 7. Observability and known limitations

LiteLLM response usage/model/request identifiers are available at the gateway boundary. Persisting per-node token usage, estimated cost, provider/model metadata and latency requires an execution evidence schema extension and is deferred to a later hardening increment. Provider retries are not enabled; retry semantics must be coordinated with DAG node idempotency.

The first implementation does not provide:
- JSON Schema resolution/validation for input_schema_ref and output_schema_ref;
- Agent tool calling or retrieval;
- streaming responses;
- human approval/resume;
- model routing/fallback policies;
- per-node token/cost persistence;
- LangGraph execution.

## 8. Implementation baseline

The first runtime adapter uses LiteLLM's unified completion interface. A mock gateway is used in tests; CI does not require provider credentials or network access. The adapter is replaceable through CompletionGateway and remains behind the existing AgentInvoker contract.

---

**End of design**
