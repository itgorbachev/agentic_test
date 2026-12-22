# sdlc-pipeline Specification

## ADDED Requirements

### Requirement: Declarative LangGraph pipeline configuration
The system SHALL load the pipeline graph (entry node, nodes, edges, tools, handlers, prompts, runtime settings) from a declarative YAML configuration and compile it into an executable LangGraph with a checkpointer.

#### Scenario: Configured pipeline compiles and runs
- **WHEN** the backend starts with `config/pipeline.yaml`
- **THEN** every configured node and edge is present in the compiled graph and a run starts at the configured entry node

#### Scenario: Lightweight tool replacement
- **WHEN** a node's declared tool alias points to a different tool implementation in the configuration/registry
- **THEN** the node uses the replacement tool without changing graph engine code

#### Scenario: New node with its own tooling
- **WHEN** a new node, its handler, and its own tool alias are added to configuration and the handler/tool registry
- **THEN** the node is compiled into the LangGraph and participates in routing and tracing without editing the graph builder

#### Scenario: Invalid configuration is rejected
- **WHEN** a node references an unknown handler, tool alias, or edge target
- **THEN** configuration validation fails before a run starts

### Requirement: Human-in-the-loop popup interactions
The system SHALL pause at human steps using LangGraph interrupts and expose a popup payload through the API, resuming with the submitted user input.

#### Scenario: Intent popup
- **WHEN** a new run reaches the intake step
- **THEN** the run waits with an intent popup accepting free-form text, and resumes with that text as the run intent

#### Scenario: grill-me clarification rounds
- **WHEN** the grill step generates clarifying questions from the grill-me/grilling skills
- **THEN** a popup displays the questions and collects answers, loops for another round when requested, and continues to PRD generation when the user finishes or the configured round limit is reached

#### Scenario: Manual PRD approval
- **WHEN** the PRD is generated from intent and grill answers
- **THEN** a popup shows the PRD document and waits for an explicit approve, rework, or reject action

#### Scenario: Manual changes approval
- **WHEN** OpenSpec propose has produced the change artifacts
- **THEN** a popup shows the change artifacts and waits for an explicit approve, rework, or reject action before build starts

#### Scenario: Final summary confirmation
- **WHEN** build, review, and tests have passed
- **THEN** a short markdown summary file is generated and a popup shows it and asks whether the user confirms OpenSpec sync and archive

### Requirement: OpenSpec-driven change lifecycle
The system SHALL create, validate, sync, and archive changes strictly through OpenSpec CLI artifacts and commands.

#### Scenario: Change creation and validation
- **WHEN** the design step runs
- **THEN** an OpenSpec change is created and populated with proposal, delta specs, design, and tasks artifacts and validated with `openspec validate`

#### Scenario: Confirmed archive
- **WHEN** the user confirms sync and archive on the final popup
- **THEN** the system validates the change, runs OpenSpec archive which syncs delta specs into main specs and moves the change to the archive, and validates the main specs

#### Scenario: Failed checks trigger rework
- **WHEN** review validation or the configured test command fails
- **THEN** the summary/join step routes the pipeline back to build with the failure output as feedback, incrementing iteration

### Requirement: Agent-agnostic clean architecture
The system SHALL depend on ports for agent, OpenSpec, shell, workspace, and tracing, with real adapters in infrastructure and fakes in tests.

#### Scenario: Agent adapter substitution
- **WHEN** a fake agent adapter is supplied to the application service
- **THEN** the full pipeline runs without OpenCode or network access

#### Scenario: OpenCode adapter invocation
- **WHEN** the OpenCode adapter runs an agent task
- **THEN** it invokes OpenCode CLI in the run workspace and returns the final assistant text

### Requirement: Trace and logging
The system SHALL emit structured trace events for node start/wait/complete/error, tool activity, decisions, and run completion to an event log and JSONL trace file.

#### Scenario: Trace captures full run
- **WHEN** a run executes end to end
- **THEN** its trace contains ordered events with run id, node id, event kind, timestamp and message, and a JSONL file is written for the run
