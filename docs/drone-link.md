# The generic drone ↔ controller link model

> **Scope.** This is a teaching reference model I designed to explain how a remote-control radio
> link works end to end. It is **not** any manufacturer's protocol, does not imitate one, and
> cannot decode one. Real systems differ widely: frequency hopping, LoRa chirp spread spectrum,
> OFDM video links, proprietary FEC and encryption. The model runs only in software, decodes only
> the frames it generated itself, and has no transmit path.

Code: [`src/openrf/sim/drone_link.py`](../src/openrf/sim/drone_link.py) (Python) and
[`web/src/engine/link.ts`](../web/src/engine/link.ts) (browser port, parity-tested).
Interactive version: the **Drone ↔ Controller Link** page of the lab.

## The two directions

```mermaid
flowchart LR
  subgraph RC["Remote controller"]
    G["Gimbals<br/>potentiometers / Hall sensors"] --> MCU["MCU<br/>11-bit ADC · framing"]
    MCU --> MOD["Modulator<br/>baseband → IF"] --> PA["PA"] --> A1["Antenna<br/>T/R switch"]
    A1 --> RX1["RX chain<br/>LNA · mixer · ADC · demod"] --> D["Display<br/>telemetry"]
  end
  subgraph DR["Drone"]
    A2["Antenna<br/>T/R switch"] --> LNA["Filter + LNA"] --> MIX["I/Q mixer"] --> ADC["ADC"] --> DSP["DSP demod<br/>sync · CRC"] --> RMCU["Radio MCU<br/>channels out"]
    RMCU --> FC["Flight controller<br/>separate computer"] --> ESC["ESCs / motors"]
    FC --> TX["TX chain<br/>telemetry"] --> A2
  end
  A1 == "uplink: commands" ==> A2
  A2 -. "downlink: telemetry" .-> A1
```

The radio system and the flight controller are separate. The radio delivers channel values over a
serial interface; flight control (stabilisation, navigation) is a different computer and is out of
scope here.

## Frame format

Both directions use the same layout, MSB first:

| Field | Bits | Purpose |
|---|---|---|
| Preamble `0xAAAA` | 16 | Known symbols: receiver gain and phase reference (pilots) |
| Sync word | 16 | `0x2DD4` uplink, `0xD42D` downlink: marks frame start and direction |
| Payload | 104 / 56 | Command or telemetry, below |
| CRC-16/CCITT-FALSE | 16 | Error detection (poly `0x1021`, init `0xFFFF`; check value `0x29B1`) |

**Uplink payload (104 bits):** sequence number (8) + 8 channels × 11-bit stick codes (88) +
flags (8). An 11-bit code maps stick position −1…+1 to 0…2047, as hobby gimbal ADCs commonly do.

**Downlink payload (56 bits):** sequence (8), battery mV (16), altitude in decimetres (16, signed),
link quality % (8), RSSI dBm (8, signed).

The CRC **detects** corrupted frames; it does not correct them. A frame with a bad CRC is dropped,
which is how packet error rate (PER) is counted.

## The ten steps

1. **Operator input → digital command.** Gimbal voltages are sampled by the controller's ADC and
   packed into the payload.
2. **Framing.** Preamble, sync word and CRC are added.
3. **Modulation.** Bits → symbols (BPSK, QPSK, 16-QAM or 2-FSK) → root-raised-cosine pulses.
4. **PA + antenna.** Transmit power and antenna gain set the EIRP (default 20 dBm controller,
   14 dBm drone, 2 dBi antennas).
5. **Propagation.** Log-distance path loss (free space at n = 2), optional obstacle loss and
   polarisation mismatch.
6. **Drone front end.** Antenna, filter, LNA. The noise floor is kTB + noise figure.
7. **Down-conversion + ADC.** To complex baseband with a residual carrier offset.
8. **Demodulation.** Matched filter, carrier-offset estimate (power-law), pilot-aided gain and
   phase correction, decisions, sync check, CRC check, channel values.
9. **Telemetry.** The drone builds its own frame.
10. **Return link.** Same physics in reverse, with the drone's lower transmit power, which is why
    the downlink usually fails first.

## Link budget

```
P_rx  = P_tx + G_tx + G_rx − L_path − L_obstacle − L_polarisation − L_cables
N     = −174 dBm/Hz + 10·log10(symbol rate) + NF
SINR  = P_rx − (N ⊕ interference)
Margin = Eb/N0 − 10 dB   (fixed design target; for uncoded BPSK/QPSK the frame error
                          rate is below 0.1 % there; 16-QAM and FSK need more)
```

Example from `openrf link --distance 1000` (QPSK, 2.44 GHz, open field):

| | Uplink | Downlink |
|---|---|---|
| SINR | 35.8 dB | 29.8 dB |
| Eb/N0 | 32.8 dB | 26.8 dB |
| Margin | 22.8 dB | 16.8 dB |
| Bit errors / CRC | 0 / OK | 0 / OK |

These are outputs of the model, not measurements.

## Validation

[EXP-005](../experiments/EXP-005-link-validation/) checks the simulator against theory: BER for
each modulation within a few percent of the closed-form AWGN curves, and frame error rate against
distance following the predicted cliff.

## What real links add (and this model leaves out)

- Frequency hopping or spread spectrum to share the band and resist interference.
- Forward error correction and interleaving, which move the PER cliff by several dB.
- Diversity antennas, adaptive rate and power.
- Authentication and encryption.
- Regulatory limits on EIRP and duty cycle per band (see [safety.md](safety.md)).
