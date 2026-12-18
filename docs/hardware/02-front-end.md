# H2 · 2.4 GHz LNA + filter front end

**Status: `DESIGNED`.** This is a written design with calculations. No schematic, layout, board or
measurement exists yet. Part numbers are deliberately left as part *classes* until I have checked
datasheets, stock and the fab's stack-up.

## Purpose

A small board that plugs in front of a receive-only SDR that tunes 2.4 GHz (the RigExpert Fobos SDR
on the [bill of materials](05-bill-of-materials.md); the H0 RTL-SDR stops at about 1.7 GHz) to
lower the system noise figure and reject strong
out-of-band signals (cellular, broadcast) that would otherwise overload the SDR.

## Block diagram

```mermaid
flowchart LR
  SMA1["SMA in<br/>antenna"] --> ESD["ESD / limiter"] --> SAW["SAW band-pass<br/>2400–2483.5 MHz"] --> LNA["MMIC LNA<br/>≈1 dB NF, ≈18 dB gain"] --> SMA2["SMA out<br/>to SDR"]
  PWR["5 V in → LDO → bias tee / LNA supply"] -.-> LNA
```

## Noise-figure cascade

Friis: `F = F1 + (F2 − 1)/G1 + (F3 − 1)/(G1·G2) + …`. A passive loss of L dB has NF = L dB.

Assumed blocks (typical values for each part class, to be confirmed against datasheets):
limiter 0.3 dB loss, SAW 1.5 dB loss, LNA NF 1.0 dB / gain 18 dB, SDR NF 6 dB.

| Chain | System NF | Noise floor in 1 MHz |
|---|---|---|
| SDR alone | 6.0 dB | −108.0 dBm |
| Limiter → **SAW → LNA** → SDR | 3.0 dB | −111.0 dBm |
| Limiter → **LNA → SAW** → SDR | 1.5 dB | −112.5 dBm |

(Computed with the Friis formula; `−174 dBm/Hz + 60 dB + NF`.)

## The trade-off

Putting the LNA first gives the best noise figure (1.5 dB) because the filter's loss is divided
by the LNA's gain. But then every strong signal outside the band, such as a nearby phone or base
station, reaches the LNA unfiltered and can compress it or create intermodulation products that
land in band.

Filter first costs about 1.4 dB of noise figure, but protects the LNA. For a monitoring receiver
that may sit near strong transmitters, I choose **filter first**. The 3 dB gain over the bare SDR
is still worth having, and a receiver that is not overloaded is worth more than one with the best
noise figure on paper.

## Layout rules I will follow

- 4-layer board: RF on top, solid ground on layer 2, power on 3.
- 50 Ω grounded coplanar waveguide. The trace width will come from the chosen fab's stack-up and
  an impedance calculator, then be checked on the H1 test coupon before H2 is ordered.
- Via fencing along RF traces, short and direct routing, no vias in the RF path.
- LNA decoupling at several values close to the supply pin; ferrite bead on the bias line.
- Footprints checked against datasheet land patterns; ESD part as close to the connector as
  possible.

## Test plan (once built)

1. S11 and S21 with a calibrated VNA that reaches 2.5 GHz (the LiteVNA 64, to 6.3 GHz; a
   NanoVNA-H/H4 stops at about 1.5 GHz), SOL + through. Expect about 16 dB gain in band and
   strong rejection outside 2400–2483.5 MHz.
2. Noise figure by the Y-factor method with a calibrated noise source, or by the gain method if
   none is available. Report the method with the number.
3. P1dB with a signal generator and a power detector that reaches 2.4 GHz (the tinySA Ultra+, or
   the Fobos SDR after a level calibration).

Results will be added here with the raw data, or the status stays `DESIGNED`.
