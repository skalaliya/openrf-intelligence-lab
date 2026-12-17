# H3 · Quadrature down-converter and dual ADC

**Status: `DESIGNED`.** Architecture and calculations only. No schematic, board or measurement
exists yet.

## Architecture

```mermaid
flowchart LR
  RF["From H2<br/>2.4 GHz"] --> DEMOD["Integrated I/Q demodulator"]
  LO["Fractional-N PLL<br/>LO synthesiser"] --> DEMOD
  DEMOD -- I --> AAF1["Anti-alias filter"] --> ADC1["ADC I<br/>12 bit"]
  DEMOD -- Q --> AAF2["Anti-alias filter"] --> ADC2["ADC Q<br/>12 bit"]
  CLK["Low-jitter clock<br/>shared"] --> ADC1
  CLK --> ADC2
  ADC1 --> IF["Capture interface<br/>(MCU or H4 FPGA)"]
  ADC2 --> IF
```

## Why complex (I/Q) sampling

A real signal's spectrum is mirror-symmetric, so +f and −f cannot be told apart. Sampling I and Q
together keeps the sign of frequency: one complex sample pair per instant covers the full band
−fs/2…+fs/2. The **ADC & I/Q** page of the lab demonstrates this with a tone on either side of the
carrier.

## Quantisation

Ideal SQNR for a full-scale sine is `6.02·N + 1.76 dB`: 74.0 dB at 12 bits. The simulator's ADC
model ([`sim/adc.py`](../../src/openrf/sim/adc.py)) reproduces this in a unit test. In practice I
will leave several dB of headroom below full scale so that peaks of a noise-like signal do not clip.

## Clock jitter limit

Jitter turns timing error into amplitude error proportional to the input frequency:

```
SNR_jitter = −20·log10(2π · f_in · t_jitter)
```

| f_in | Jitter (rms) | SNR limit | Comment |
|---|---|---|---|
| 10 MHz | 1 ps | 84.0 dB | Above the 12-bit limit (74 dB): fine |
| 10 MHz | 10 ps | 64.0 dB | ENOB limited to about 10.3 bits: the clock wastes 2 bits |
| 2.44 GHz | 1 ps | 36.3 dB | Why I do not sample 2.4 GHz directly |

So the clock for H3 needs jitter well under 10 ps rms, and the ADCs for I and Q must share it.

## I/Q imbalance

A gain mismatch and a phase mismatch φ between I and Q leave an image of each signal at the
mirror frequency. With the gain ratio g = 10^(gain_dB/20), the image rejection ratio is:

```
IRR = 10·log10( (1 + 2g·cos φ + g²) / (1 − 2g·cos φ + g²) )
```

0.5 dB and 3° give about 28 dB: a strong signal at +100 kHz leaves an image 28 dB down at
−100 kHz. The simulator implements this impairment and a test checks the measured image level
against the formula. Digital correction (estimating ε and φ from the signal) is on the roadmap.

## DC offset and LO leakage

Zero-IF receivers see a spike at 0 Hz from LO self-mixing. The DSP removes the mean before
analysis, and the validation stage flags recordings with DC above −20 dBc. Tuning the LO slightly
off the signal of interest keeps it out of the spike.

## Storage

| Format | Bytes/sample | MB/s at 2.4 MS/s | GB/hour |
|---|---|---|---|
| `cu8` | 2 | 4.8 | 17.3 |
| `ci16_le` | 4 | 9.6 | 34.6 |
| `cf32_le` | 8 | 19.2 | 69.1 |

12-bit samples fit `ci16_le`, which is what H3 captures would be stored as.
