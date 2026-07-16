<!-- GENERATED FILE — do not edit by hand.
     Source of truth: skills/*/library.yaml
     Regenerate: python -m jeevs.skills.library > docs/architecture/skill-dependency-graph.md -->

# Skill Dependency Graph

38 skills; edges point from a skill to what it requires.
Skills without edges are standalone (composable with anything).

```mermaid
flowchart LR
    access_control_implementation[access-control-implementation] --> auth_flow_implementation[auth-flow-implementation]
    auth_flow_implementation[auth-flow-implementation] --> fastapi_service_scaffold[fastapi-service-scaffold]
    contract_testing[contract-testing] --> api_contract_design[api-contract-design]
    contract_testing[contract-testing] --> test_suite_design[test-suite-design]
    fastapi_service_scaffold[fastapi-service-scaffold] --> api_contract_design[api-contract-design]
    fastapi_service_scaffold[fastapi-service-scaffold] --> async_task_discipline[async-task-discipline]
    fastapi_service_scaffold[fastapi-service-scaffold] --> configuration_management[configuration-management]
    frontend_data_flow[frontend-data-flow] --> api_contract_design[api-contract-design]
    load_testing[load-testing] --> observability_wiring[observability-wiring]
    pipeline_engineering[pipeline-engineering] --> git_workflow[git-workflow]
    query_optimization[query-optimization] --> sqlalchemy_data_access[sqlalchemy-data-access]
    release_orchestration[release-orchestration] --> pipeline_engineering[pipeline-engineering]
    resilience_patterns[resilience-patterns] --> async_task_discipline[async-task-discipline]
    retrieval_pipeline[retrieval-pipeline] --> model_integration[model-integration]
    schema_migration[schema-migration] --> relational_schema_design[relational-schema-design]
    sqlalchemy_data_access[sqlalchemy-data-access] --> relational_schema_design[relational-schema-design]
    accessibility_audit[accessibility-audit]
    android_release_config[android-release-config]
    android_vitals_optimization[android-vitals-optimization]
    containerization[containerization]
    context_engineering[context-engineering]
    database_operations[database-operations]
    dependency_audit[dependency-audit]
    design_system_construction[design-system-construction]
    flutter_rendering_optimization[flutter-rendering-optimization]
    platform_channel_integration[platform-channel-integration]
    prompt_engineering[prompt-engineering]
    redis_caching[redis-caching]
    riverpod_state_architecture[riverpod-state-architecture]
    static_analysis_policy[static-analysis-policy]
    technical_writing[technical-writing]
    threat_modeling[threat-modeling]
    token_economics[token-economics]
```
