# Prompt Optimizer

## Mandatory UI Design Contract

- `design/UI-DESIGN-SPEC.md`, `design/tokens.json` and the original PNGs under `design/reference/` are the authoritative visual baseline for desktop UI work.
- Preserve approved layout, component structure, and progressive disclosure. Do not substitute a simpler structure for implementation convenience.
- Obtain user approval for significant departures from approved design. Keep the source references byte-for-byte intact.
- Include screenshots from the actual rendered application for every UI change. The design references and standalone mockups are comparison material.
- Verify interaction behavior and visual fidelity independently using the checklists under `design/acceptance/`. Record **PASS**, **FAIL**, or **NOT RUN** with supporting evidence. Final visual approval belongs to the user.
- Record native Windows acceptance separately from Linux Qt rendering. Windows acceptance is a merge requirement for the 2.1 rollout.
