# Linux workflows for RF data

How I work with the recordings from a shell. Everything here runs on Linux or macOS with standard
tools plus `jq`, and assumes you have built the corpus (`uv run openrf corpus && uv run openrf pipeline`).

## 1. Look before you load

```bash
du -sh data/raw data/interim data/processed      # how big is each layer?
ls -lhS data/raw/*.sigmf-data | head -3          # biggest files first
ls data/raw/*.sigmf-meta | wc -l                 # how many recordings?
```

One complex sample in `cf32_le` is 8 bytes, so a file's size tells you its length:

```bash
f=data/raw/rec_0000.sigmf-data
bytes=$(stat -c %s "$f" 2>/dev/null || stat -f %z "$f")   # GNU or BSD stat
echo "$((bytes / 8)) complex samples"
```

## 2. Read the metadata with jq

```bash
jq '.global | {rate: ."core:sample_rate", prov: ."openrf:provenance", mod: ."openrf:scenario".modulation}' \
  data/raw/rec_0000.sigmf-meta

# every recording's modulation and SNR as TSV
for m in data/raw/*.sigmf-meta; do
  jq -r '[input_filename, .global."openrf:scenario".modulation, .global."openrf:scenario".snr_db] | @tsv' "$m"
done | sort -k3 -n | head

# class balance
jq -r '.global."openrf:scenario".modulation' data/raw/*.sigmf-meta | sort | uniq -c
```

## 3. Peek at raw samples

```bash
# first 4 complex samples as float32 pairs (I Q I Q ...)
od -A d -t f4 -N 32 data/raw/rec_0000.sigmf-data

# or through the CLI
uv run openrf inspect data/raw/rec_0000.sigmf-meta
```

## 4. Check integrity

The writer stores a SHA-512 of the data file in `core:sha512`:

```bash
m=data/raw/rec_0000.sigmf-meta
want=$(jq -r '.global."core:sha512"' "$m")
have=$( (sha512sum 2>/dev/null || shasum -a 512) < "${m%.sigmf-meta}.sigmf-data" | cut -d' ' -f1)
[ "$want" = "$have" ] && echo OK || echo MISMATCH
```

The processed layer has SHA-256 checksums in `data/processed/manifest.json`.

## 5. Validation reports

```bash
jq -r '.status' data/interim/*.validation.json | sort | uniq -c       # PASS / WARN / FAIL counts
jq -r 'select(.status != "PASS") | "\(.recording_id) \(.issues | join("; "))"' data/interim/*.validation.json | head
```

## 6. Logs

Pipeline logs are JSON lines, one event per line, written to stderr and to `data/pipeline.log`:

```bash
jq -r 'select(.level == "WARNING") | "\(.recording) \(.issues)"' data/pipeline.log | head
jq -r '.event' data/pipeline.log | sort | uniq -c    # events by type
jq 'select(.event == "pipeline_done")' data/pipeline.log
```

## 7. Processes, resources and the server

```bash
uv run openrf serve --port 8000 &                 # start the API in the background
curl -s localhost:8000/api/health | jq            # transmit_capability is always false
ss -ltnp | grep 8000 || lsof -iTCP:8000 -sTCP:LISTEN
htop                                               # watch CPU while experiments run
kill %1
```

## 8. Moving data around

```bash
# archive the processed layer with checksums
tar -czf openrf-processed.tgz -C data processed
sha256sum openrf-processed.tgz > openrf-processed.tgz.sha256

# copy to another machine, resumable, preserving times
rsync -avP data/processed/ user@host:/srv/openrf/processed/
```

## 9. When real hardware arrives (H0)

```bash
SoapySDRUtil --find                     # list attached SDRs
SoapySDRUtil --probe="driver=rtlsdr"    # capabilities, gain ranges, sample rates
uv run openrf serve                     # the soapy:default source appears in /api/sources
```

Captures from real hardware must be stored with `openrf:provenance` set to `RECORDED`, and
reviewed before sharing (see [../safety.md](../safety.md)).
