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
| H0 | Commercial RX-only SDR through SoapySDR (an RTL-SDR at 433 MHz) | `UNVALIDATED` adapter code | [01](01-architecture-tradeoffs.md) |
| H1 | Educational circuits: LC band-pass filter, attenuator pad, 50 Ω microstrip coupon | `PLANNED` | [04](04-pcb-lifecycle.md) |
| H2 | LNA + filter front-end board for 2.4 GHz, ahead of a receive-only SDR that reaches 2.4 GHz | `DESIGNED` | [02](02-front-end.md) |
| H3 | Quadrature down-converter + dual ADC | `DESIGNED` | [03](03-adc-iq.md) |
| H4 | FPGA/SoC capture interface, only if data rates require it | `PLANNED` | [01](01-architecture-tradeoffs.md) |
| H5 | Field monitoring station | `NOT_STARTED` | below |

All stages are **receive-only** ([ADR 0004](../adr/0004-receive-only-first.md)).

For what someone needs to try the project today, from a browser to an RTL-SDR, see the
README's [what you need](../../README.md#try-it-what-you-need).

## Validation plan per stage

| Stage | First test | Reference | Pass criterion |
|---|---|---|---|
| H0 | Capture a CW tone from a signal generator through a known attenuator | Generator level and attenuator value | Measured frequency within the SDR's ppm spec; level consistent after a one-time gain calibration |
| H1 | S21/S11 of the filter, pad and coupon | VNA reaching at least 2.5 GHz, calibrated with SOL standards | Pass-band and attenuation within a stated tolerance of the simulated response |
| H2 | Gain, S11 and noise figure | VNA; noise figure by the Y-factor method with a noise source, or the gain method with a terminated input | Gain and NF within a few dB of the design cascade |
| H3 | Image rejection, SNR/SINAD with a clean tone | Signal generator, FFT analysis with this repository's DSP | IRR and SNR against the calculated limits |
| H5 | Long-duration passive capture | Known, lawful local transmissions (e.g. broadcast) | Stable noise floor, no clipping, metadata complete |

## Which instrument tests which stage

A stage can only be validated with instruments that reach its band. The
[bill of materials](05-bill-of-materials.md) checks this for every row: a test fails if an
instrument is assigned to a stage whose band it does not cover.

| Stage | Band | Receiver | Test gear |
|---|---|---|---|
| H0 | 433 MHz | RTL-SDR Blog V4 (to 1.766 GHz) | Synthesiser (range not yet verified) + attenuators; tinySA Ultra+ as a level reference |
| H1 | 433 MHz–2.4835 GHz | — | LiteVNA 64 (to 6 GHz). The coupon sets the H2 trace width, so it is measured at 2.4 GHz too |
| H2 | 2400–2483.5 MHz | RigExpert Fobos SDR (receive-only, to 6 GHz) | LiteVNA 64; tinySA Ultra+ for P1dB; noise source not yet chosen |
| H3 | 2400–2483.5 MHz | H3 itself | A 2.4 GHz tone: the synthesiser's range is not yet verified (a declared gap) |
| H5 | 2400–2483.5 MHz | Fobos SDR, later H2/H3 | — |

An RTL-SDR (to about 1.7 GHz) and a NanoVNA-H/H4 (to about 1.5 GHz) cannot test anything at
2.4 GHz, so the RTL-SDR stays on H0 work at 433 MHz.

## H5 · Field station (not started)

Weatherproof enclosure, GNSS-disciplined reference clock, power budget, a remote Linux host and
the H2/H3 receiver. Lawful passive measurement only. Recordings are reviewed against a privacy
checklist before any publication, and only aggregate statistics or clearly public signals would be
published.
