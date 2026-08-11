#!/usr/bin/env python3
"""Small, dependency-free demonstration of a statistical text watermark.

This reproduces the green-list/logit-bias construction from the public
watermarking literature. It is not compatible with any provider's private
watermark and cannot attribute text to a particular model.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import random
import struct
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Detection:
    scored_tokens: int
    green_tokens: int
    green_fraction: float
    z_score: float
    one_sided_p: float


def _context_bytes(context: Sequence[int], candidate: int) -> bytes:
    values = (*context, candidate)
    return b"".join(struct.pack(">Q", value) for value in values)


def is_green(
    key: bytes,
    context: Sequence[int],
    candidate: int,
    gamma: float,
) -> bool:
    """Return a keyed, context-dependent preferred-token assignment."""
    digest = hashlib.blake2b(
        _context_bytes(context, candidate), key=key, digest_size=8
    ).digest()
    value = int.from_bytes(digest, "big") / 2**64
    return value < gamma


def _sample_token(
    rng: random.Random,
    *,
    key: bytes,
    context: Sequence[int],
    vocabulary_size: int,
    gamma: float,
    delta: float,
    watermarked: bool,
) -> int:
    """Sample from a uniform toy model, optionally adding a green-token bias."""
    if not watermarked:
        return rng.randrange(vocabulary_size)

    green_weight = math.exp(delta)
    weights = [
        green_weight if is_green(key, context, token, gamma) else 1.0
        for token in range(vocabulary_size)
    ]
    return rng.choices(range(vocabulary_size), weights=weights, k=1)[0]


def generate(
    *,
    token_count: int,
    vocabulary_size: int,
    key: bytes,
    context_width: int,
    gamma: float,
    delta: float,
    watermarked: bool,
    seed: int,
) -> list[int]:
    """Generate toy token IDs with the same interface an LLM sampler needs."""
    rng = random.Random(seed)
    tokens: list[int] = []
    for _ in range(token_count):
        context = tokens[-context_width:] if len(tokens) >= context_width else ()
        token = _sample_token(
            rng,
            key=key,
            context=context,
            vocabulary_size=vocabulary_size,
            gamma=gamma,
            delta=delta,
            watermarked=watermarked and len(context) == context_width,
        )
        tokens.append(token)
    return tokens


def detect(
    tokens: Sequence[int],
    *,
    key: bytes,
    context_width: int,
    gamma: float,
) -> Detection:
    """Recompute green assignments and test excess green-token frequency."""
    if len(tokens) <= context_width:
        return Detection(0, 0, 0.0, 0.0, 1.0)

    scored_tokens = len(tokens) - context_width
    green_tokens = sum(
        is_green(
            key,
            tokens[index - context_width : index],
            tokens[index],
            gamma,
        )
        for index in range(context_width, len(tokens))
    )

    expected = scored_tokens * gamma
    variance = scored_tokens * gamma * (1.0 - gamma)
    z_score = (green_tokens - expected) / math.sqrt(variance)
    one_sided_p = 0.5 * math.erfc(z_score / math.sqrt(2.0))
    return Detection(
        scored_tokens,
        green_tokens,
        green_tokens / scored_tokens,
        z_score,
        one_sided_p,
    )


def replace_tokens(
    tokens: Sequence[int],
    *,
    rate: float,
    vocabulary_size: int,
    seed: int,
) -> list[int]:
    """Model lexical substitution by independently replacing some token IDs."""
    rng = random.Random(seed)
    edited = list(tokens)
    for index in range(len(edited)):
        if rng.random() < rate:
            edited[index] = rng.randrange(vocabulary_size)
    return edited


def _format_detection(label: str, result: Detection) -> str:
    return (
        f"{label:<18} n={result.scored_tokens:4d} "
        f"green={result.green_fraction:6.3f} "
        f"z={result.z_score:7.3f} p={result.one_sided_p:.3g}"
    )


def demo(args: argparse.Namespace) -> int:
    key = args.key.encode("utf-8")
    common = {
        "token_count": args.tokens,
        "vocabulary_size": args.vocabulary,
        "key": key,
        "context_width": args.context,
        "gamma": args.gamma,
        "delta": args.delta,
        "seed": args.seed,
    }
    plain = generate(watermarked=False, **common)
    marked = generate(watermarked=True, **common)
    light_edit = replace_tokens(
        marked,
        rate=args.light_edit,
        vocabulary_size=args.vocabulary,
        seed=args.seed + 1,
    )
    heavy_edit = replace_tokens(
        marked,
        rate=args.heavy_edit,
        vocabulary_size=args.vocabulary,
        seed=args.seed + 2,
    )
    detector = {"key": key, "context_width": args.context, "gamma": args.gamma}

    print("Toy keyed green-list watermark (not a provider detector)")
    print(_format_detection("unwatermarked", detect(plain, **detector)))
    print(_format_detection("watermarked", detect(marked, **detector)))
    print(_format_detection("exact copy", detect(list(marked), **detector)))
    print(
        _format_detection(
            f"{args.light_edit:.0%} replaced", detect(light_edit, **detector)
        )
    )
    print(
        _format_detection(
            f"{args.heavy_edit:.0%} replaced", detect(heavy_edit, **detector)
        )
    )
    print(
        _format_detection(
            f"first {args.short} tokens", detect(marked[: args.short], **detector)
        )
    )
    return 0


def audit_file(path: Path) -> dict[str, object]:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    non_ascii: dict[str, int] = {}
    suspicious: list[dict[str, object]] = []
    for offset, character in enumerate(text):
        if ord(character) > 127:
            label = f"U+{ord(character):04X} {unicodedata.name(character, 'UNKNOWN')}"
            non_ascii[label] = non_ascii.get(label, 0) + 1
        category = unicodedata.category(character)
        codepoint = ord(character)
        is_variation_selector = (
            0xFE00 <= codepoint <= 0xFE0F
            or 0xE0100 <= codepoint <= 0xE01EF
        )
        if category in {"Cf", "Cs", "Co", "Cn", "Zl", "Zp"} or is_variation_selector:
            suspicious.append(
                {
                    "offset": offset,
                    "codepoint": f"U+{codepoint:04X}",
                    "name": unicodedata.name(character, "UNKNOWN"),
                    "category": category,
                }
            )
    return {
        "bytes": len(raw),
        "lines": text.count("\n"),
        "words": len(text.split()),
        "utf8": True,
        "nfc": unicodedata.is_normalized("NFC", text),
        "crlf": raw.count(b"\r\n"),
        "nul": raw.count(b"\x00"),
        "non_ascii": non_ascii,
        "suspicious": suspicious,
    }


def audit(args: argparse.Namespace) -> int:
    for name in args.files:
        path = Path(name)
        result = audit_file(path)
        print(path)
        print(
            "  "
            f"bytes={result['bytes']} words={result['words']} lines={result['lines']} "
            f"UTF-8={result['utf8']} NFC={result['nfc']} "
            f"CRLF={result['crlf']} NUL={result['nul']}"
        )
        print(f"  non-ASCII: {result['non_ascii'] or 'none'}")
        print(f"  suspicious controls/separators: {result['suspicious'] or 'none'}")
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest="command", required=True)

    simulate = commands.add_parser("demo", help="run generation/detection demo")
    simulate.add_argument("--tokens", type=int, default=500)
    simulate.add_argument("--short", type=int, default=12)
    simulate.add_argument("--vocabulary", type=int, default=256)
    simulate.add_argument("--context", type=int, default=1)
    simulate.add_argument("--gamma", type=float, default=0.5)
    simulate.add_argument("--delta", type=float, default=0.8)
    simulate.add_argument("--light-edit", type=float, default=0.05)
    simulate.add_argument("--heavy-edit", type=float, default=0.5)
    simulate.add_argument("--seed", type=int, default=1729)
    simulate.add_argument("--key", default="demo-key-not-for-production")
    simulate.set_defaults(func=demo)

    inspect = commands.add_parser("audit", help="inspect text for hidden Unicode")
    inspect.add_argument("files", nargs="+")
    inspect.set_defaults(func=audit)
    return root


def main(argv: Iterable[str] | None = None) -> int:
    args = parser().parse_args(argv)
    if getattr(args, "gamma", 0.5) <= 0 or getattr(args, "gamma", 0.5) >= 1:
        raise SystemExit("--gamma must be between 0 and 1")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
