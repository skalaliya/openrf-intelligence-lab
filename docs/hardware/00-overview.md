# Hardware programme

The software runs today on simulated data. The hardware programme is how it will meet real
signals, in small stages, each with its own test plan. **Nothing below has been manufactured or
measured yet.** I keep the status of every item explicit so that design work is never mistaken
for a result.

## Status vocabulary

| Status | Meaning |
|---|---|
| `NOT_STARTED` | Idea only |
| `PLANNED` | Scope and test plan written |
| `DESIGNED` | Architecture, part classes and calculations written down. **No schematic, layout or board exists unless the stage says so** |
| `SIMULATED` | Circuit or EM simulation done (e.g. filter response, trace impedance) |
| `MANUFACTURED` | Boards fabricated and assembled |
| `UNVALIDATED` | Code or hardware exists but has not been tested against a known reference |
| `VALIDATED` | Measured against a reference, with the method and data in the repository |

## Stages

| Stage | What | Status | Detail |
|---|---|---|---|
| H0 | Commercial RX-only SDR through SoapySDR (e.g. an RTL-SDR) | `UNVALIDATED` adapter code | [01](01-architecture-tradeoffs.md) |
| H1 | Educational circuits: LC band-pass filter, attenuator pad, 50 Ω microstrip coupon | `PLANNED` | [04](04-pcb-lifecycle.md) |
| H2 | LNA + filter front-end board for 2.4 GHz | `DESIGNED` | [02](02-front-end.md) |
| H3 | Quadrature down-converter + dual ADC | `DESIGNED` | [03](03-adc-iq.md) |
| H4 | FPGA/SoC capture interface, only if data rates require it | `PLANNED` | [01](01-architecture-tradeoffs.md) |
| H5 | Field monitoring station | `NOT_STARTED` | below |

All stages are **receive-only** ([ADR 0004](../adr/0004-receive-only-first.md)).

## Validation plan per stage

| Stage | First test | Reference | Pass criterion |
|---|---|---|---|
| H0 | Capture a CW tone from a signal generator through a known attenuator | Generator level and attenuator value | Measured frequency within the SDR's ppm spec; level consistent after a one-time gain calibration |
| H1 | S21/S11 of the filter and pad | NanoVNA, calibrated with SOL standards | Pass-band and attenuation within a stated tolerance of the simulated response |
| H2 | Gain, S11 and noise figure | VNA; noise figure by the Y-factor method with a noise source, or the gain method with a terminated input | Gain and NF within a few dB of the design cascade |
| H3 | Image rejection, SNR/SINAD with a clean tone | Signal generator, FFT analysis with this repository's DSP | IRR and SNR against the calculated limits |
| H5 | Long-duration passive capture | Known, lawful local transmissions (e.g. broadcast) | Stable noise floor, no clipping, metadata complete |

## H5 · Field station (not started)

Weatherproof enclosure, GNSS-disciplined reference clock, power budget, a remote Linux host and
the H2/H3 receiver. Lawful passive measurement only. Recordings are reviewed against a privacy
checklist before any publication, and only aggregate statistics or clearly public signals would be
published.
