# ADR 0004 · Receive-only hardware first; no transmit capability

**Status:** Accepted

## Context

The project is about understanding and measuring the radio environment. Transmitting adds
regulatory obligations, engineering risk (PA linearity, spurious emissions, antenna isolation) and
the potential for misuse that receive-only research does not need.

## Decision

- Every hardware stage (H0–H5) is receive-only. The HAL has no transmit method, the SoapySDR
  adapter opens RX streams only, and `/api/health` reports `transmit_capability: false`.
- The drone link model simulates both directions **in software only** and decodes only the frames
  it generated itself. It is a generic teaching model, not any manufacturer's protocol.
- No functionality for jamming, spoofing, interception of third-party communications, decryption
  or control of devices will be added.

## Consequences

- The platform cannot be repurposed for interference by changing a flag.
- Some interesting experiments (closed-loop link measurements) are out of scope. If they are ever
  needed, they would use a cabled, attenuated test setup and appropriate licensing, documented
  in a new ADR.
