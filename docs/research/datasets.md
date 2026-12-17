# Public RF datasets: what exists and how this project relates

I surveyed public datasets before deciding to generate my own corpus. **Licences and availability
change. Check each dataset's current licence and terms at its source before downloading or using
it.** Nothing from these datasets is included in this repository.

| Dataset | What it is | Notes for this project |
|---|---|---|
| RadioML 2016.10a / 2018.01a (DeepSig) | Labelled synthetic + over-the-air-like I/Q frames across many modulations and SNRs | The usual benchmark for modulation classification. Known issues discussed in the literature: very short frames, and splits that are not grouped by source. Licence reported as non-commercial (verify) |
| TorchSig (and Sig53 / WidebandSig53) | Open-source toolkit that generates large synthetic signal datasets with impairments | Closest in spirit to my generator but much larger. Good comparison target for EXP-001 |
| SigMF example recordings | Example captures in the SigMF format | Useful to test my reader against files written by other tools |
| Recordings from open SDR communities | Varied over-the-air captures | Provenance and consent vary widely. I would only use clearly public, lawful signals and check the terms |

## Why I generate my own corpus

1. **Labels I can trust.** Every scenario parameter is known exactly and written into the SigMF
   metadata, so ground truth is not an assumption.
2. **Grouping.** I control recordings as units, which makes the leakage experiment (EXP-002)
   possible and every other split honest.
3. **Reproducibility.** A seed regenerates the whole corpus bit for bit; no 10 GB download.
4. **Licensing.** No redistribution questions.

The cost is obvious: a simulator only contains the effects I put into it. That is why EXP-006
(the sim-to-real gap on recorded captures) is the first experiment planned after H0 is validated,
and why every result in this repository is labelled `SIMULATED`.

## How I would use a public dataset

- Re-split it by source or capture session where the metadata allows, and report both the
  original and the grouped split.
- Keep its licence and citation next to any result that uses it.
- Never mix public data into the simulated corpus without a provenance column that says so.
