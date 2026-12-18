# Bill of materials

**Status: estimates.** Nothing on this list has been bought, built or measured. The list is what
each stage in [00-overview.md](00-overview.md) would need, priced from supplier pages on the date
shown, so that the cost of the hardware programme is known before any of it is ordered.

The machine-readable list is [`bom.csv`](bom.csv). The totals and the table below are generated
from it by `openrf bom` (or `make bom`), and a test fails if they are out of date.

## Rules the CSV follows

- **Every price is an estimate with a date and a source URL.** Prices change; the date says when
  the page was read. Rows with no verifiable price stay in the list, unpriced, with the reason,
  and are counted separately rather than guessed.
- **AUD first.** Australian suppliers are used where one lists the part. Otherwise the USD or GBP
  price is converted at the Reserve Bank of Australia's published rate for a stated date, and
  shipping and import GST come on top.
- **Frequency coverage is checked, not assumed.** Each stage has an RF band (table below). A row
  that states a frequency range must cover the band of every stage it is assigned to, or
  `openrf bom` and the test suite refuse the file. Rows whose range could not be read from the
  manufacturer or distributor leave it blank and say why; they are not used as evidence that a
  stage can be measured.
- **Representative parts are not selections.** H2 and H3 are paper designs with part *classes*
  ([02](02-front-end.md), [03](03-adc-iq.md)). Each class is priced with one stocked, mainstream
  part; the final part is chosen when the schematic is drawn. The H1–H3 rows are the headline
  parts only: passives, regulators, anti-alias filters, a capture microcontroller, station power
  and cabling are not yet listed, so the totals are a floor, not a budget.
- **Receive-only.** Every receiver on the list is receive-only hardware ([ADR 0004](../adr/0004-receive-only-first.md)).
  Test gear with an output (the VNA, the synthesiser) is used cabled to the device under test,
  through attenuators where needed, and never connected to an antenna.

## Stage bands

| Stage | Band the stage must work in | Why |
|---|---|---|
| H0 | 433–435 MHz | A nominal window around 433 MHz, where the roadmap keeps H0 work with a commercial SDR |
| H1 | 433–2483.5 MHz | The LC filter is at 433 MHz, but the 50 Ω coupon confirms the trace width used on H2 |
| H2 | 2400–2483.5 MHz | The front end's band |
| H3 | 2400–2483.5 MHz | Its RF input comes from H2 |
| H4 | none | Digital capture only |
| H5 | 2400–2483.5 MHz | The station uses the H2/H3 receive chain |

## The 2.4 GHz mismatch this check fixes

The earlier notes planned to test the 2.4 GHz front end with an RTL-SDR as the receiver and a
NanoVNA for S-parameters. An RTL-SDR Blog V4 tunes 500 kHz–1.766 GHz and a NanoVNA-H/H4 measures
to about 1.5 GHz, so neither could have tested H2, and the H1 coupon that sets the H2 trace width
needs a VNA that reaches 2.4 GHz as well. `tests/test_bom.py` assigns both instruments to H2 and
checks that the coverage rule rejects them.

| Instrument | Range | Stages it is assigned to |
|---|---|---|
| RTL-SDR Blog V4 | 0.5–1766 MHz | H0 only |
| RigExpert Fobos SDR (receive-only, SoapySDR plugin) | 25–6000 MHz | H2 receiver, H5 |
| LiteVNA 64 | 0.05–6000 MHz | H1, H2 |
| tinySA Ultra+ | 0.1–5300 MHz (Ultra mode above 900 MHz) | H0 level reference, H2 P1dB |

The roadmap suggested an ADALM-Pluto as the 2.4 GHz receiver. I chose the Fobos SDR instead
because the Pluto has a transmitter, and ADR 0004 keeps every stage receive-only so that the
platform cannot be repurposed by changing a flag.

## Totals and items

<!-- BOM:START -->

<!-- Generated from bom.csv by `openrf bom`. Do not edit by hand. -->

Prices are **estimates** read from supplier pages on 2026-12-19, in AUD including GST where the supplier shows it. Nothing on this list has been bought.
Prices in other currencies are converted at the [RBA](https://www.rba.gov.au/statistics/frequency/exchange-rates.html) rate per AUD of 2026-12-18 (0.5055 GBP, 0.6466 USD), before shipping and import GST.

| Total | AUD | Unpriced items |
|---|---:|---:|
| Starter kit: H0 and the test gear | 1,442.46 | 1 |
| Receiver H0–H3 | 2,470.06 | 2 |
| Everything, including the H4 FPGA and the H5 station | 3,980.91 | 2 |

| Stage | Item | Kind | Range (MHz) | Qty | Unit (AUD) | Supplier, date |
|---|---|---|---|---:|---:|---|
| H0 | RTL-SDR Blog V4 dongle with dipole antenna kit | receiver | 0.5–1766 | 1 | 84.98 | [RTL-SDR Blog (official store)](https://www.rtl-sdr.com/product/rtl-sdr-blog-v4-r828d-rtl2832u-1ppm-tcxo-sma-software-defined-radio-with-dipole-antenna/), 2026-12-19 |
| H0, H2 | tinySA Ultra+ ZS406 spectrum analyser | instrument | 0.1–5300 | 1 | 262.84 | [R&L Electronics (US, tinySA-listed reseller)](https://www.randl.com/index.php?main_page=advanced_search_result&search_in_description=1&keyword=tinysa), 2026-12-19 |
| H0, H2, H3 | Analog Devices EVAL-ADF4351EB1Z synthesiser evaluation board | instrument | — | 1 | 503.90 | [DigiKey Australia](https://www.digikey.com.au/en/products/detail/analog-devices-inc/EVAL-ADF4351EB1Z/3542782), 2026-12-19 |
| H0, H2 | Mini-Circuits VAT-10W2+ 10 dB SMA attenuator, DC-6 GHz | accessory | 0–6000 | 3 | 64.72 | [DigiKey Australia](https://www.digikey.com.au/en/products/detail/mini-circuits/VAT-10W2/20526825), 2026-12-19 |
| H0, H1, H2 | Amphenol RF 135101-01-12.00 SMA male-male RG-316 cable, 305 mm | accessory | 0–3000 | 3 | 34.27 | [DigiKey Australia](https://www.digikey.com.au/en/products/detail/amphenol-rf/135101-01-12-00/2003901), 2026-12-19 |
| H1, H2 | LiteVNA 64 vector network analyser | instrument | 0.05–6000 | 1 | 293.77 | [R&L Electronics (US, tinySA-listed reseller)](https://www.randl.com/index.php?main_page=advanced_search_result&search_in_description=1&keyword=litevna), 2026-12-19 |
| H1, H2 | 4-layer PCB, 5 pieces, up to 100x100 mm, impedance controlled | board | — | 1 | not priced | JLCPCB or PCBWay |
| H1, H2 | Molex 0732511150 end-launch SMA jack, to 18 GHz | rf-part | 0–18000 | 8 | 13.95 | [DigiKey Australia](https://www.digikey.com.au/en/products/result?keywords=0732511150), 2026-12-19 |
| H2, H5 | RigExpert Fobos SDR receiver | receiver | 25–6000 | 1 | 688.22 | [GigaParts (US dealer)](https://www.gigaparts.com/rig-expert-fobos-sdr-receiver.html), 2026-12-19 |
| H2 | Broadband noise source with a calibrated ENR table | instrument | — | 1 | not priced | not chosen |
| H2 | Fairview Microwave ST0645 50-ohm SMA termination, to 6 GHz | accessory | 0–6000 | 1 | 25.21 | [DigiKey Australia](https://www.digikey.com.au/en/products/detail/fairview-microwave/ST0645/21854708), 2026-12-19 |
| H2 | Qorvo QPQ1907SR 2.4 GHz BAW band-pass filter | rf-part | — | 1 | 6.49 | [DigiKey Australia](https://www.digikey.com.au/en/products/result?keywords=QPQ1907SR), 2026-12-19 |
| H2 | Qorvo QPL9547 MMIC LNA, 0.1-6 GHz | rf-part | 100–6000 | 1 | 11.86 | [DigiKey Australia](https://www.digikey.com.au/en/products/result?keywords=QPL9547TR7), 2026-12-19 |
| H2 | Infineon ESD101-B1-02ELS RF ESD diode, 0.2 pF | rf-part | — | 1 | 0.74 | [DigiKey Australia](https://www.digikey.com.au/en/products/result?keywords=ESD101-B1-02ELS%20E6327), 2026-12-19 |
| H3 | Analog Devices ADL5380 I/Q demodulator, 0.4-6 GHz | rf-part | 400–6000 | 1 | 30.82 | [DigiKey Australia](https://www.digikey.com.au/en/products/result?keywords=ADL5380ACPZ-R7), 2026-12-19 |
| H3 | Analog Devices ADF4351 fractional-N PLL with VCO | rf-part | — | 1 | 43.18 | [DigiKey Australia](https://www.digikey.com.au/en/products/result?keywords=ADF4351BCPZ-RL7), 2026-12-19 |
| H3 | Analog Devices LTC2292 dual 12-bit 40 MS/s ADC | rf-part | — | 1 | 75.04 | [DigiKey Australia](https://www.digikey.com.au/en/products/result?keywords=LTC2292CUP%23PBF), 2026-12-19 |
| H3 | Crystek CCHD-575 24.576 MHz low-jitter clock oscillator | rf-part | — | 1 | 34.45 | [DigiKey Australia](https://www.digikey.com.au/en/products/result?keywords=CCHD-575-25-24.576), 2026-12-19 |
| H4 | DFRobot PYNQ-Z2 board (Xilinx Zynq-7020) | compute | — | 1 | 684.44 | [DigiKey Australia](https://www.digikey.com.au/en/products/detail/dfrobot/DFR0600/10136559), 2026-12-19 |
| H5 | Raspberry Pi 5 Model B 8 GB | compute | — | 1 | 283.85 | [Core Electronics](https://core-electronics.com.au/raspberry-pi-5-model-b-8gb.html), 2026-12-19 |
| H5 | Ritec H0364A IP65 ABS enclosure, 250x200x130 mm | station | — | 1 | 95.95 | [Altronics](https://www.altronics.com.au/p/h0364a-ritec-250lx200wx130hmm-ip65-sealed-abs-enclosure/), 2026-12-19 |
| H5 | Leo Bodnar LBE-1420 GPSDO locked clock source | station | — | 1 | 217.61 | [Leo Bodnar (official store)](https://leobodnar.com/shop/index.php?main_page=product_info&cPath=107&products_id=393), 2026-12-19 |
| H5 | 2.4 GHz 9 dBi outdoor omnidirectional antenna, N female (AC-OAN-2090) | station | — | 1 | 229.00 | [Wiltronics](https://www.wiltronics.com.au/?p=65961), 2026-12-19 |

<!-- BOM:END -->

## Known gaps

- **Tone source (H0, H2, H3).** The synthesiser board is the only tone source: for H0's first
  cabled test at 433 MHz, H2's P1dB test and H3's 2.4 GHz test. Its frequency range could not be
  read from the manufacturer, so it carries no range and is not counted as covering any stage.
  H0 and H2 still have a receiver that covers their band; H3 has none, so the BOM cannot yet show
  that H3 is measurable. `KNOWN_GAPS` and `UNVERIFIED_RANGES` in
  [`bom.py`](../../src/openrf/hardware/bom.py) declare this, and tests fail if either changes
  without the lists being updated.
- **Fobos SDR price.** The only dealer price found is a US "VIP" price after a mail-in rebate,
  with no currency stated, so it is a lower bound.
- **Noise source.** No affordable noise source with a calibrated ENR was found from a verified
  supplier. H2's noise figure will be measured by the gain method until one is chosen, and the
  report will say which method was used.
- **PCB fabrication.** Fabs quote interactively; the price is taken at order time from the chosen
  stack-up.
- **Unverified ranges.** The synthesiser's lower limit, the BAW filter's exact passband edges and
  the outdoor antenna's band edges could not be read from a primary source, so those rows carry no
  frequency range.
- **Lifecycle.** The RF ESD diode is marked Not For New Designs and the dual ADC had low stock on
  the day; both need an alternative before a schematic is drawn.
