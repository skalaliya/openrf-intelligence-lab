"""OpenRF Intelligence Lab.

An open-source platform connecting electromagnetic physics, RF engineering,
software-defined radio, DSP, data engineering and machine learning.

Package layout (each sub-package has a single responsibility):

- ``openrf.sim``       – mathematically grounded signal, channel, ADC and link simulation
- ``openrf.dsp``       – spectral analysis, filtering, measurements, demodulation
- ``openrf.io``        – SigMF recording reader/writer
- ``openrf.hal``       – hardware abstraction layer (simulated, file playback, SDR adapters)
- ``openrf.pipeline``  – raw -> validated -> cleaned -> features data pipeline
- ``openrf.ml``        – research experiments with leakage-safe evaluation
- ``openrf.api``       – FastAPI service with WebSocket streaming for the web lab
"""

from openrf.provenance import Provenance

__version__ = "0.2.0a1"

__all__ = ["Provenance", "__version__"]
