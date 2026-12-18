# PCB lifecycle (KiCad) and H1 educational boards

**Status: `PLANNED`.** No KiCad project is committed yet. This is the process I will follow and
the checklist each board has to pass.

## Lifecycle

```mermaid
flowchart LR
  REQ["Requirements<br/>+ test plan"] --> SCH["Schematic<br/>ERC clean"] --> SIM["Simulate<br/>filter / impedance"] --> LAY["Layout<br/>DRC clean"] --> REV["Self-review<br/>checklist"] --> FAB["Gerbers + drill<br/>+ BOM + CPL"] --> BUILD["Fabricate<br/>+ assemble"] --> TEST["Bring-up<br/>+ measure"] --> DOC["Results<br/>in repo"]
  TEST -. issues .-> SCH
```

Status follows the vocabulary in [00-overview.md](00-overview.md). `DESIGNED` there means a
written design with calculations; for a board to move further, the KiCad schematic and layout
must be committed (ERC/DRC clean), then `SIMULATED` → `MANUFACTURED` → `VALIDATED`, the last only
when measurements and raw data are in the repository. H2 and H3 are currently paper designs: no
schematic or layout exists yet.

## H1 boards

| Board | Teaches | Measurement |
|---|---|---|
| LC band-pass filter (e.g. 433 MHz, 3rd order) | Component tolerance, parasitics, why the real response shifts from the ideal one | S21 / S11 with the VNA vs the simulated response |
| π attenuator pad (e.g. 10 dB) | Resistor values, power rating, flatness with frequency | S21 flatness, S11 |
| 50 Ω microstrip / GCPW coupon | Controlled impedance from the fab stack-up | S11 / time-domain return up to 2.5 GHz; confirms the trace width used for H2, so the VNA must reach 2.4 GHz |

## Review checklist

- ERC and DRC clean, with any waivers written down.
- Footprints checked against datasheet land patterns.
- RF traces impedance-controlled, via-fenced, no stubs; ground pour stitched.
- Decoupling close to every supply pin.
- Test points for supply rails; SMA footprints matched to the connector part.
- Fabrication notes: stack-up, impedance control requested, surface finish.
- BOM with manufacturer part numbers and alternates; CPL checked against the footprint origins.

## Repository layout (when boards exist)

```
hardware/
  h1-lc-filter/      KiCad project, fab outputs, measurement data, README with status
  h1-attenuator/
  h1-coupon/
  h2-lna-frontend/
```
