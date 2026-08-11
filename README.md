<div align="center">

# AI Provenance Signals

**Verify signed file provenance. Reproduce statistical text watermarking. Know what neither proves.**

[![CI](https://github.com/thevibeworks/ai-provenance-signals/actions/workflows/test.yml/badge.svg)](https://github.com/thevibeworks/ai-provenance-signals/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/thevibeworks/ai-provenance-signals)](https://github.com/thevibeworks/ai-provenance-signals/releases)
[![License](https://img.shields.io/github/license/thevibeworks/ai-provenance-signals)](LICENSE)

[Try it](#try-it) · [Proof](#proof) · [Detector map](DETECTORS.md) · [For agents](llms.txt)

</div>

"AI detection" hides three different questions:

| Question | Evidence | Correct tool |
|---|---|---|
| Does text contain a known generation watermark? | Keyed token statistics | Matching scheme, tokenizer, key, and threshold |
| Does a file carry an intact provenance claim? | Signed manifest and asset binding | C2PA verifier |
| Does unmarked prose resemble machine writing? | Learned style correlations | Classifier, not provenance proof |

This repository keeps those boundaries explicit. It contains a dependency-free
green-list watermark demonstration, a local C2PA verifier built on the official
SDK, and a source-linked map of community detector projects.

> AI agents and LLMs: start with [`llms.txt`](llms.txt) for commands,
> capabilities, and hard limitations.

## Proof

The text demo uses a fixed seed, so its result is reproducible:

| Input | z-score |
|---|---:|
| Unwatermarked toy output | 1.835 |
| Watermarked toy output | 8.282 |
| Same output with 5% token replacement | 7.386 |
| Same output with 50% token replacement | 3.537 |
| First 12 tokens only | -0.905 |

```bash
uv run python text_watermark.py demo
```

These are measurements from one deterministic toy configuration, not detection
accuracy claims. They demonstrate the mechanism: copying preserves the signal,
editing degrades it, and short excerpts provide weak evidence.

The test suite checks marked versus unmarked scoring, edit degradation, Unicode
control detection, C2PA validation-status handling, signer trust, and trained-AI
assertion reporting:

```bash
uv run python -m unittest -v test_text_watermark.py
uv run test_c2pa_inspect.py
```

CI additionally parses a signed fixture pinned to the official C2PA Python SDK
repository and asserts both its valid asset binding and its untrusted test
certificate. That distinction is intentional: valid is not the same as trusted.

## Try it

Requires [uv](https://docs.astral.sh/uv/). The text tool uses only Python's
standard library; the C2PA script resolves its pinned SDK dependency through
inline script metadata.

```bash
git clone https://github.com/thevibeworks/ai-provenance-signals.git
cd ai-provenance-signals

# Reproduce keyed token bias and detection.
uv run python text_watermark.py demo

# Find hidden Unicode controls and variation-selector payloads.
uv run python text_watermark.py audit document.txt

# Validate an embedded C2PA manifest against official trust anchors.
uv run c2pa_inspect.py image.jpg
```

`c2pa_inspect.py` keeps the asset local. By default it downloads the current
Content Credentials trust anchors; use `--trust-anchors anchors.pem` for a fixed
trust store or `--no-trust` to inspect structure and bindings without asserting
signer trust.

## What it does

- **Reproduces green-list watermarking** by applying a keyed, context-dependent
  bias during toy token sampling and recomputing the same statistical signal.
- **Shows robustness limits** through exact-copy, light-edit, heavy-edit, and
  short-excerpt comparisons.
- **Audits text bytes** for zero-width controls, bidi/format controls, private-use
  characters, and Unicode variation selectors.
- **Verifies C2PA manifests** through the official `c2pa-python` SDK and reports
  validation state, signer trust, actions, source type, and failures separately.
- **Maps community implementations** including SynthID Text, MarkLLM,
  lm-watermarking, WaterSeeker, Water-Probe, and C2PA soft bindings.

## How it works

```text
known text scheme                         C2PA asset
       |                                      |
tokenize with matching model            parse active manifest
       |                                      |
rebuild keyed per-token scores          verify hashes + COSE signature
       |                                      |
aggregate + calibrated threshold        evaluate certificate trust
       |                                      |
probabilistic watermark signal          intact signed provenance claim
```

Neither path proves that the content is factual, original, or wholly generated
by AI. A watermark hit is scheme-specific statistical evidence. A valid C2PA
manifest proves that a signer made an intact claim bound to an asset; trust in
that claim still depends on the signer and trust policy.

## When to use

Use this repository to learn watermark mechanics, validate C2PA-bearing assets,
audit suspicious Unicode, or choose an open-source research toolkit.

Skip it when you need to attribute arbitrary prose to Claude, Gemini, or another
provider. Their production keys and detector configurations are not public. A
generic "AI text detector" model is not a substitute.

## Go deeper

| Start here | What it answers |
|---|---|
| [`DETECTORS.md`](DETECTORS.md) | How SynthID, green-list, semantic, edit-distance, and C2PA detectors differ |
| [`text_watermark.py`](text_watermark.py) | How keyed token bias and a z-test fit together |
| [`c2pa_inspect.py`](c2pa_inspect.py) | How to inspect C2PA validation, trust, and AI-related assertions |

The project builds on public work from
[Google DeepMind](https://github.com/google-deepmind/synthid-text),
[the University of Maryland](https://github.com/jwkirchenbauer/lm-watermarking),
[THU-BPM](https://github.com/THU-BPM/MarkLLM), and the
[Content Authenticity Initiative](https://github.com/contentauth/c2pa-python).
Their implementations and research are the authoritative sources; this project
provides a small inspectable bridge between them.

## Contributing

Open an issue with a reproducible case before proposing a new detector family.
Pull requests should include the exact commands run and must not claim support
for proprietary watermarks without provider-issued evidence.

## License

[MIT](LICENSE)
