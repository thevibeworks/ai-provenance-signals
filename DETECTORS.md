# Watermark detector landscape

Date checked: 2026-08-10 America/Los_Angeles (2026-08-11 UTC)

## The decisive distinction

There is no single "AI watermark detector." Three different problems are often
collapsed under that name:

| Question | Evidence | Correct detector |
|---|---|---|
| Does this text contain a known generation watermark? | Keyed token statistics | The matching SynthID, KGW, or other scheme-specific detector |
| Does this file carry an intact provenance claim? | Signed manifest, asset hash, certificate chain | C2PA verifier |
| Does this unmarked text look machine-written? | Learned stylistic/distributional features | AI-text classifier, with weak provenance value |

The third cannot substitute for either of the first two. A language model or
RoBERTa classifier can estimate that prose resembles its training examples, but
it cannot cryptographically validate C2PA or reconstruct an unknown secret token
watermark.

## Detecting SynthID-Text

Google's public reference implementation exposes the complete mechanism for
watermarks generated with a configuration you control. It does not expose the
production keys used by Google services and is not a Gemini or Claude oracle.

The detector needs:

1. The exact tokenizer and generated-token boundary.
2. `ngram_len`, the integer key sequence, and compatible hashing behavior.
3. The same context-repetition and end-of-sequence masks.
4. A detector calibrated for this key, model family, text distribution, and
   token length.

For each eligible n-gram, the detector hashes the token IDs together with every
watermark key and reconstructs binary G-values. Repeated contexts are masked
because treating them as independent would produce invalid confidence. Scores
can then be computed three ways:

- **Mean:** average all unmasked G-values.
- **Weighted mean:** give earlier watermark depths more weight; Google's default
  weights decrease linearly from 10 to 1. This needs length-specific thresholds
  at the desired false-positive rate.
- **Bayesian:** train a small detector on independent but representative marked
  and unmarked samples. It outputs a score in `[0, 1]` and must be trained for
  each unique watermark key.

Generation modifies the post-temperature, top-k candidate distribution. The
reference implementation computes a keyed binary G-value for each candidate and
watermark depth, then repeatedly reweights token probabilities. The
"distortionary" variant corresponds to a multi-leaf tournament. Detection does
not need the original model weights, but it does need the private configuration.

Operational failure modes are tokenizer drift, including prompt tokens in the
score, repeated n-grams, using a threshold calibrated at another length,
low-entropy output, and testing a key/model pair the detector was not trained
for. A forced binary answer hides these failures; production results need an
`uncertain` state.

Primary implementation:
<https://github.com/google-deepmind/synthid-text>

## Detecting green-list and related token watermarks

The Kirchenbauer green-list detector reconstructs the keyed preferred-token set
at every position. If `T` independent positions contain `G` preferred tokens and
the null preferred fraction is `gamma`, its basic statistic is:

```text
z = (G - T * gamma) / sqrt(T * gamma * (1 - gamma))
```

A high z-score rejects the hypothesis that tokens came from an unwatermarked
distribution. Real implementations must ignore repeated n-grams and use exactly
the generation tokenizer, pseudo-random function, context width, key, and
normalization. The official research implementation recommends a moderate
context width and documents the tradeoff: wider contexts are harder to infer but
less robust to edits.

Other families require different detectors:

- **Unigram/fixed partition:** count membership in a key-fixed vocabulary set.
  More edit-robust, but easier to estimate from many outputs.
- **Entropy-aware schemes such as SWEET/EWD:** score only or weight high-entropy
  positions, which avoids claiming evidence where generation had little choice.
- **EXP/ITS edit-distance schemes:** align observed tokens against a keyed random
  sequence, often with dynamic programming, to tolerate insertions/deletions.
- **Semantic schemes such as SIR, X-SIR, SemStamp:** reconstruct key-conditioned
  semantic regions or embedding directions. They may survive more paraphrasing
  or translation but inherit embedding-model drift and calibration risk.
- **Publicly verifiable/learned schemes such as UPV:** use a published verifier
  or learned network while attempting to keep the generation key private. Public
  verification increases spoofing and adaptive-removal pressure.

The local `text_watermark.py` reproduces the first green-list statistic with a
toy sampler. It can detect only outputs made with its own configuration.

Primary implementation:
<https://github.com/jwkirchenbauer/lm-watermarking>

## Detecting C2PA Content Credentials

C2PA is not a pixel, text, or language-model watermark. It is a container and
cryptographic provenance system. Verification has four separate layers:

1. **Structure:** locate the active manifest; parse its CBOR/JUMBF/COSE data,
   claim, assertions, ingredients, and references.
2. **Integrity:** recompute assertion hashes and the mandatory hard binding from
   the manifest to the asset. A byte-range or format-aware hash excludes the
   manifest storage region itself.
3. **Authenticity:** validate the COSE signature, certificate profile and
   validity, timestamp, revocation information, and chain to a configured trust
   anchor.
4. **Meaning:** read signed actions and assertions. For example,
   `digitalSourceType=.../trainedAlgorithmicMedia` is the signer's assertion that
   trained AI created the asset. Validation proves that assertion is intact and
   attributable to the signer; it does not independently prove the assertion is
   true.

These states must remain separate:

- **Manifest present** is not the same as cryptographically valid.
- **Valid** is not the same as chained to a trusted signer.
- **Trusted assertion of AI generation** is not a forensic model prediction.
- **No manifest** says nothing about whether AI was used.

If an embedded manifest was stripped, C2PA can use a **soft binding**. A
vendor-specific invisible watermark extractor or perceptual fingerprint yields
an identifier, a resolver retrieves the remote manifest, and ordinary C2PA
validation runs afterward. C2PA defines the interoperable linkage and registry;
it does not define one universal soft-binding algorithm. The recovered match is
weaker than the mandatory cryptographic hard binding and needs adversarial-match
handling.

The official registry currently includes image/audio/video schemes and several
text entries: zero-width-character watermarks, Unicode variation-selector
payloads, SimHash/MinHash fingerprints, and a registered semantic-embedding
watermark. Registry presence is an identifier allocation, not C2PA endorsement
or independent validation of a vendor's robustness claims. SynthID is not in the
registry as of the date above.

Official resources:

- Specification: <https://spec.c2pa.org/specifications/specifications/2.4/specs/C2PA_Specification.html>
- Python verifier: <https://github.com/contentauth/c2pa-python>
- CLI verifier: <https://opensource.contentauthenticity.org/docs/c2patool/docs/usage/>
- Soft-binding registry: <https://github.com/c2pa-org/softbinding-algorithm-list>

This directory includes `c2pa_inspect.py`, a thin wrapper around the official
`c2pa-python` verifier. It downloads the official trust anchors unless given
`--no-trust` or a local PEM file, then reports validation state, signer trust,
actions, source types, and all non-success validation findings.

```bash
cd ai-provenance-signals
uv run c2pa_inspect.py image.jpg
uv run c2pa_inspect.py --json image.jpg
uv run c2pa_inspect.py --no-trust image.jpg
```

Do not treat `validation_state=Valid` alone as trusted provenance. Check the
signing-credential trust result and the actual action/source-type assertion.

## Community detectors and models

| Project | Detects | Needs matching key/config? | Best use |
|---|---|---:|---|
| [SynthID Text](https://github.com/google-deepmind/synthid-text) | SynthID mean, weighted, Bayesian scores | Yes | Reproduce or deploy your own SynthID-compatible mark |
| [MarkLLM](https://github.com/THU-BPM/MarkLLM) | KGW, SynthID, Unigram, SIR/X-SIR, EXP/ITS, SemStamp and others | Usually | Compare algorithms, quality, attacks, and thresholds |
| [lm-watermarking](https://github.com/jwkirchenbauer/lm-watermarking) | KGW family | Yes | Canonical green-list implementation and robustness work |
| [WaterSeeker](https://github.com/THU-BPM/WaterSeeker) | Known KGW/Aar segments inside long mixed documents | Yes | Locate a marked excerpt rather than score a whole document |
| [Water-Probe](https://github.com/THU-BPM/Watermarked_LLM_Identification) | Black-box evidence that an API's sampling is watermarked | No initial key, but many controlled queries | Identify watermarking behavior at a model endpoint |
| [WaterPark](https://github.com/JACKPURCELL/sok-llm-watermark) | Multiple configured schemes under attacks | Yes | Robustness benchmarking, not universal detection |
| [c2pa-python](https://github.com/contentauth/c2pa-python) / `c2patool` | C2PA manifests, signatures, bindings, trust | Trust material, not LM key | Provenance validation |

MarkLLM is the broadest community experimentation surface found. Some of its
semantic schemes require downloaded model weights, but those models implement a
specific watermark's generator/detector. They are not trained to discover
Claude's or Gemini's private mark from arbitrary prose.

Hugging Face "AI-generated text detector" checkpoints are generally raw-text
binary classifiers. They learn model/style/domain correlations, not watermark
keys. Their output is a heuristic `P(AI)`, is vulnerable to distribution shift
and editing, and cannot validate a provider attribution. Calling one a watermark
detector is a category error.

## Can an unknown private watermark be discovered?

Sometimes, under a much stronger experiment than inspecting one document:

- **Water-Probe** sends crafted prompts repeatedly to an API and measures stable
  token-selection bias. It identifies watermarking behavior at the endpoint; it
  does not prove that one arbitrary document came from that endpoint.
- **Watermark stealing** attacks estimate fixed or green-list preferences from
  many sampled outputs, sometimes through mixed-integer optimization. Success is
  scheme-dependent and can enable both removal and spoofing.
- **Watermark distillation** shows that a student model trained on enough marked
  teacher output can learn to emit the signal. That is evidence that some marks
  leak statistically, not a general detector.
- Key bags, context-dependent keys, rotation, high context width, low signal
  strength, limited log-probability access, and rate limits make inference more
  difficult.

Relevant research:

- Water-Probe: <https://arxiv.org/abs/2410.03168>
- Watermark stealing with mixed-integer programming: <https://arxiv.org/abs/2405.19677>
- Learnability/distillation: <https://arxiv.org/abs/2312.04469>

For a proprietary provider watermark, inspecting a few prose samples is
insufficient. Without the provider's detector or configuration, a
Water-Probe-style black-box study would require a controlled corpus, many
samples per prompt, fixed model/version/sampling conditions, held-out controls,
and a prespecified statistical test. Even a positive result would identify a
sampling bias, not recover the provider's official detector or prove attribution
of an arbitrary document.
