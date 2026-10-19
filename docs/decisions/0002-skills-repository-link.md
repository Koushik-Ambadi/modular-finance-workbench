# ADR 0002: Link reusable skills as a Git submodule

- Status: accepted
- Date: 2026-10-18
- Decision owner: project

## Context

The reusable `skills` repository is an independently evolving project. Its project lifecycle guidance is useful during development, and the user wants it available from this repository without merging its ownership or history into the engine.

## Decision

Track `skills/` as a Git submodule pointing to `https://github.com/Koushik-Ambadi/skills.git`. Keep `D:\skills` as the sibling development checkout when available. Make reusable skill changes in that independent project, review them there, then deliberately advance the engine's submodule pointer when the updated revision should be used here.

## Alternatives considered

- Vendor a copy: rejected because it duplicates the skill source and makes parallel evolution/synchronization unclear.
- Keep only an absolute local path: rejected because the workflow would not be represented for other checkouts.
- Treat the engine and skills as one repository: rejected because they have different ownership, release cadence, and reusable scope.

## Consequences

- Fresh engine checkouts must initialize submodules (`git submodule update --init --recursive`).
- The engine records the exact skills revision used; changes to skills remain a separate commit in the skills repository.
- The engine pins shared guidance to a specific revision. Skills revisions should be fetched from the configured remote before project work; reusable skill changes require user review under the shared maintenance process.

## Reconsider when

The skills project changes its hosting or distribution model, or using it as a submodule materially disrupts normal development.
