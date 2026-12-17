# Safety, ethics and regulatory notes

OpenRF is a **receive-only** research and education platform. This page explains what that
means in practice and what the project will not do.

## What the project will not do

The project does not and will not contain functionality for:

- transmitting, jamming or any intentional interference;
- spoofing or replaying signals;
- intercepting, decoding or storing private communications;
- decoding, imitating or reverse-engineering proprietary or encrypted drone protocols;
- taking control of, or interfering with, any drone or third-party system.

How this is enforced in the code:

- The hardware abstraction layer has no transmit method. `SoapySDRSource` only opens an RX stream.
- `/api/health` reports `transmit_capability: false`, and the UI displays the same.
- The drone link is a generic teaching model ([drone-link.md](drone-link.md)). It decodes only
  frames that the simulator itself generated.
- Feature extraction uses signal statistics (power, spectrum shape, moments). No stage demodulates
  third-party content.

Contributions that add any of the above will not be accepted (see
[CONTRIBUTING.md](../CONTRIBUTING.md)).

## Data handling

- Every recording carries `openrf:provenance`: `SIMULATED`, `RECORDED` or `LIVE`. Missing or
  unknown values are treated as `SIMULATED`, so synthetic data can never be presented as a real
  observation.
- Simulated data is labelled as such everywhere it is shown, including every screen of the lab.
- Real captures (once H0 is validated) are reviewed before sharing. Only signals that are clearly
  public and lawful to receive would be published, preferably as aggregate statistics rather than
  raw I/Q. Recordings that could contain personal or private communications are not published.

## Regulatory notes (Australia)

This project targets Australian requirements (the ACMA), so these notes refer to Australian
arrangements. **They are my reading, not legal advice, and rules change.** Check the current
instruments at the ACMA and the Federal Register of Legislation before relying on any of it.

- **Transmitting** on most bands requires a licence. Low-power devices such as hobby drone
  controllers commonly operate under the ACMA's *Radiocommunications (Low Interference Potential
  Devices) Class Licence* (LIPD), which sets band-specific EIRP limits (for example in the
  2400–2483.5 MHz and 915–928 MHz bands). This project does not transmit, so it relies on none of
  this; the link model uses these bands only as realistic examples.
- **Receiving** radio signals is not generally licensed, but intercepting communications and
  using or disclosing their content is restricted by Commonwealth law. I have not reviewed the
  specific provisions, so treat this as a pointer to check, not a summary. The project's design
  (no demodulation of third-party content, no publication of private communications) is meant to
  stay well clear of it.
- **Drone operation** is regulated by CASA. This project does not fly anything.

Other countries have their own equivalents (e.g. FCC Part 15 in the US). Anyone using the code is
responsible for complying with the law where they are.

## Reporting

If you find something in the repository that could enable harm, please report it privately as
described in [SECURITY.md](../SECURITY.md).
