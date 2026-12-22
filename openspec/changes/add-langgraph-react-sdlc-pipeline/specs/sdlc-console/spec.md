# sdlc-console Specification

## ADDED Requirements

### Requirement: React graph console preserving existing visual style
The system SHALL render the SDLC pipeline graph, HUD, event ticker, legend, and node inspector as a React application using the existing monochrome visual language and backend pipeline/state data.

#### Scenario: Graph rendered from backend configuration
- **WHEN** the browser opens the console
- **THEN** the graph nodes and edges are built from the backend pipeline configuration and node statuses update from polled run state

#### Scenario: Node inspector
- **WHEN** the user clicks a graph node
- **THEN** the inspector shows node metadata, status, visits, and the node's trace events

### Requirement: Popup dialogs for HITL steps
The system SHALL render modal popup windows for every human interrupt and submit user responses to the backend.

#### Scenario: Free-form intent input
- **WHEN** the run waits on an intent popup
- **THEN** a modal appears with a textarea and a submit action that sends the entered intent

#### Scenario: grill-me Q&A popup
- **WHEN** the run waits on a grill popup
- **THEN** the modal shows generated questions, an answers textarea, and continue/finish actions

#### Scenario: Approval popups
- **WHEN** the run waits on PRD, changes, or sync+archive approval
- **THEN** the modal renders the relevant documents, optional comment field, and approve/rework/reject actions and posts the selected action

#### Scenario: Summary confirmation popup
- **WHEN** the run waits on the final gate
- **THEN** the modal shows the generated summary content and clearly asks whether the user confirms sync and archive

### Requirement: Live state and controls
The console SHALL start new runs, reset the view, disable start while active, display run status/meta/timers, and update the graph/ticker/modal as the backend run changes state.

#### Scenario: Start and poll run
- **WHEN** the user starts the pipeline
- **THEN** the console creates a run through the API and polls state until a popup, completion, rejection, or failure is reached

#### Scenario: Error visibility
- **WHEN** a run fails in the backend
- **THEN** the HUD shows an error state and the ticker shows the failure event
