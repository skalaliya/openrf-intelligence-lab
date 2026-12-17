# SDR architecture trade-offs

**Status:** design notes. H0 adapter code exists and is `UNVALIDATED`; H4 is `PLANNED`.

## Receiver architectures

| Architecture | How it works | Strengths | Weaknesses | Where it fits |
|---|---|---|---|---|
| Superheterodyne | Mix to a fixed IF, filter sharply, then to baseband | Excellent selectivity; mature | Image frequency needs a filter; more parts | Classic radios, high-dynamic-range receivers |
| Zero-IF (direct conversion) | Mix straight to 0 Hz with an I/Q mixer | Few parts; easy to integrate; wide tuning | DC offset, LO leakage, I/Q imbalance (image) | Most modern SDR chips; my H3 design |
| Low-IF | Mix to a small IF (e.g. a few hundred kHz) then digitise | Avoids DC problems of zero-IF | Image is close in frequency; needs good I/Q balance | Narrowband IoT receivers |
| Direct RF sampling | ADC digitises the RF itself | Simplest analogue chain; very flexible | Needs GS/s ADCs, very low clock jitter, high power | Wideband instruments, high-end SDR |

The simulator models the zero-IF impairments directly: DC offset, I/Q gain and phase imbalance
(with the image rejection ratio checked by a unit test) and residual carrier offset.

## Why zero-IF for H3

At 2.44 GHz, direct sampling would need a multi-GS/s ADC and sub-picosecond clock jitter
(see [03-adc-iq.md](03-adc-iq.md): 1 ps of jitter alone limits SNR to about 36 dB at
2.44 GHz). Down-converting first means the ADC only sees a few MHz of bandwidth, where the same
1 ps of jitter limits SNR to about 84 dB, comfortably above a 12-bit converter's 74 dB.

## H0 · commercial SDR first

Before designing anything, the pipeline should meet real samples through hardware that is known
to work. `SoapySDRSource` in [`hal/sources.py`](../../src/openrf/hal/sources.py) opens an RX stream
(`SOAPY_SDR_RX`, `CF32`) on any SoapySDR device. It has never been run against a physical device,
so it is labelled `UNVALIDATED` in the code, the API and the UI.

## H4 · when an FPGA becomes necessary

| Interface | Practical throughput | Complex samples at 16 bit I + 16 bit Q |
|---|---|---|
| USB 2.0 high-speed | ~35–40 MB/s | ~8–10 MS/s |
| USB 3 | ~300+ MB/s | ~75 MS/s |
| 1 Gb Ethernet | ~110 MB/s | ~27 MS/s |

Below about 8 MS/s a microcontroller or USB bridge can stream samples directly. Above that, an
FPGA (iCE40/ECP5 class, or a Zynq SoC) decimates and packetises before the host. I will only build
H4 if an experiment needs the bandwidth.
