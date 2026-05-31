#!/usr/bin/env python3
"""Remove configurable consecutive ASCII fragments from txt files."""

from __future__ import annotations

import argparse
import bisect
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


ENCODINGS = ("utf-8-sig", "utf-8", "gb18030")
CONFIG_FILE_NAME = "config.json"
DEFAULT_CONFIG = {
    "input_dir": "input",
    "output_dir": "output",
    "min_ascii_run_length": 8,
    "include_ascii_spaces": True,
}


@dataclass(frozen=True)
class Config:
    input_dir: Path
    output_dir: Path
    min_ascii_run_length: int
    include_ascii_spaces: bool


@dataclass(frozen=True)
class DeletedFragment:
    file_name: str
    index_start: int
    index_end: int
    line: int
    column: int
    before4: str
    after4: str
    content: str


@dataclass(frozen=True)
class ProcessedFile:
    input_path: Path
    output_path: Path | None
    encoding: str | None
    deleted: list[DeletedFragment]
    error: str | None = None


def read_text_with_fallback(path: Path) -> tuple[str, str]:
    errors: list[str] = []

    for encoding in ENCODINGS:
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                return handle.read(), encoding
        except UnicodeDecodeError as exc:
            errors.append(f"{encoding}: {exc}")

    joined = "; ".join(errors)
    raise UnicodeError(f"cannot decode with {', '.join(ENCODINGS)} ({joined})")


def write_text_utf8(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def line_starts_for(text: str) -> list[int]:
    starts = [0]
    for match in re.finditer(r"\r\n|\r|\n", text):
        starts.append(match.end())
    return starts


def line_column_at(line_starts: list[int], index: int) -> tuple[int, int]:
    line_number = bisect.bisect_right(line_starts, index)
    column_number = index - line_starts[line_number - 1] + 1
    return line_number, column_number


def ascii_candidate_pattern(
    min_ascii_run_length: int, include_ascii_spaces: bool
) -> re.Pattern[str]:
    char_class = r"[\t\x20-\x7e]" if include_ascii_spaces else r"[\x21-\x7e]"
    return re.compile(f"{char_class}{{{min_ascii_run_length},}}")


def clean_text(
    text: str, file_name: str, candidate_pattern: re.Pattern[str]
) -> tuple[str, list[DeletedFragment]]:
    line_starts = line_starts_for(text)
    deleted: list[DeletedFragment] = []
    output_parts: list[str] = []
    last_index = 0

    for match in candidate_pattern.finditer(text):
        segment = match.group(0)
        start = match.start()
        end = match.end()
        line, column = line_column_at(line_starts, start)

        output_parts.append(text[last_index:start])
        deleted.append(
            DeletedFragment(
                file_name=file_name,
                index_start=start,
                index_end=end,
                line=line,
                column=column,
                before4=text[max(0, start - 4) : start],
                after4=text[end : end + 4],
                content=segment,
            )
        )
        last_index = end

    output_parts.append(text[last_index:])
    return "".join(output_parts), deleted


def txt_files_in(input_dir: Path) -> list[Path]:
    files = [
        path
        for path in input_dir.iterdir()
        if path.is_file() and path.suffix.lower() == ".txt"
    ]
    return sorted(files, key=lambda path: path.name.lower())


def process_file(
    input_path: Path, output_dir: Path, candidate_pattern: re.Pattern[str]
) -> ProcessedFile:
    try:
        original_text, encoding = read_text_with_fallback(input_path)
        cleaned_text, deleted = clean_text(
            original_text, input_path.name, candidate_pattern
        )
        output_path = output_dir / input_path.name
        write_text_utf8(output_path, cleaned_text)
        return ProcessedFile(input_path, output_path, encoding, deleted)
    except Exception as exc:  # noqa: BLE001 - keep batch processing resilient.
        return ProcessedFile(input_path, None, None, [], str(exc))


def as_json_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def fenced_text(value: str) -> str:
    fence = "```"
    while fence in value:
        fence += "`"
    return f"{fence}text\n{value}\n{fence}"


def build_report(config: Config, results: list[ProcessedFile]) -> str:
    processed_count = sum(1 for result in results if result.error is None)
    failed_count = sum(1 for result in results if result.error is not None)
    deleted_count = sum(len(result.deleted) for result in results)

    lines = [
        "# Deleted ASCII Content Report",
        "",
        f"- Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"- Input directory: `{config.input_dir}`",
        f"- Output directory: `{config.output_dir}`",
        f"- Minimum ASCII run length: {config.min_ascii_run_length}",
        f"- Include ASCII spaces/tabs: {config.include_ascii_spaces}",
        "- Preserve line breaks: True",
        f"- Processed txt files: {processed_count}",
        f"- Failed txt files: {failed_count}",
        f"- Deleted fragments: {deleted_count}",
        "",
    ]

    if not results:
        lines.extend(
            [
                "No `.txt` files were found in the first level of `input/`.",
                "",
            ]
        )
        return "\n".join(lines)

    for result in results:
        lines.extend([f"## {result.input_path.name}", ""])

        if result.error is not None:
            lines.extend(["- Status: failed", f"- Error: {result.error}", ""])
            continue

        lines.extend(
            [
                "- Status: processed",
                f"- Source encoding: `{result.encoding}`",
                f"- Output file: `{result.output_path}`",
                f"- Deleted fragments: {len(result.deleted)}",
                "",
            ]
        )

        if not result.deleted:
            lines.extend(
                ["No ASCII fragments matching the configured threshold were deleted.", ""]
            )
            continue

        for index, item in enumerate(result.deleted, start=1):
            lines.extend(
                [
                    f"### Deleted fragment {index}",
                    "",
                    f"- Line / column: {item.line} / {item.column}",
                    f"- Character range: {item.index_start}-{item.index_end} (0-based, end exclusive)",
                    f"- Before 4 chars: {as_json_string(item.before4)}",
                    f"- After 4 chars: {as_json_string(item.after4)}",
                    "- Deleted content:",
                    "",
                    fenced_text(item.content),
                    "",
                ]
            )

    return "\n".join(lines)


def load_raw_config(config_path: Path) -> dict[str, object]:
    raw_config = dict(DEFAULT_CONFIG)

    if config_path.exists():
        with config_path.open("r", encoding="utf-8") as handle:
            loaded = json.load(handle)
        if not isinstance(loaded, dict):
            raise ValueError(f"{config_path} must contain a JSON object")
        if (
            "include_ascii_whitespace" in loaded
            and "include_ascii_spaces" not in loaded
        ):
            loaded["include_ascii_spaces"] = loaded["include_ascii_whitespace"]
        raw_config.update(loaded)

    return raw_config


def resolve_config_path(base_dir: Path, value: object, key: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"config key {key!r} must be a non-empty string")

    path = Path(value)
    if not path.is_absolute():
        path = base_dir / path
    return path.resolve()


def config_from_args(args: argparse.Namespace, script_dir: Path) -> Config:
    config_path = args.config.resolve()
    raw_config = load_raw_config(config_path)

    input_value = str(args.input_dir) if args.input_dir is not None else raw_config["input_dir"]
    output_value = (
        str(args.output_dir) if args.output_dir is not None else raw_config["output_dir"]
    )
    min_length_value = (
        args.min_ascii_run_length
        if args.min_ascii_run_length is not None
        else raw_config["min_ascii_run_length"]
    )
    include_spaces_value = raw_config["include_ascii_spaces"]

    if not isinstance(min_length_value, int) or min_length_value < 1:
        raise ValueError("min_ascii_run_length must be an integer greater than 0")
    if not isinstance(include_spaces_value, bool):
        raise ValueError("include_ascii_spaces must be true or false")

    return Config(
        input_dir=resolve_config_path(script_dir, input_value, "input_dir"),
        output_dir=resolve_config_path(script_dir, output_value, "output_dir"),
        min_ascii_run_length=min_length_value,
        include_ascii_spaces=include_spaces_value,
    )


def parse_args() -> argparse.Namespace:
    script_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(
        description="Remove configurable consecutive ASCII fragments from input txt files."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=script_dir / CONFIG_FILE_NAME,
        help="JSON config file. Default: config.json next to this script.",
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        default=None,
        help="Override the input directory from config.json.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Override the output directory from config.json.",
    )
    parser.add_argument(
        "--min-ascii-run-length",
        type=int,
        default=None,
        help="Override the minimum consecutive ASCII length from config.json.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    script_dir = Path(__file__).resolve().parent
    config = config_from_args(args, script_dir)

    config.input_dir.mkdir(parents=True, exist_ok=True)
    config.output_dir.mkdir(parents=True, exist_ok=True)

    candidate_pattern = ascii_candidate_pattern(
        config.min_ascii_run_length, config.include_ascii_spaces
    )
    txt_files = txt_files_in(config.input_dir)
    results = [process_file(path, config.output_dir, candidate_pattern) for path in txt_files]

    report = build_report(config, results)
    report_path = config.output_dir / "deleted_report.md"
    write_text_utf8(report_path, report)

    processed_count = sum(1 for result in results if result.error is None)
    failed_count = sum(1 for result in results if result.error is not None)
    deleted_count = sum(len(result.deleted) for result in results)

    print(f"Input directory: {config.input_dir}")
    print(f"Output directory: {config.output_dir}")
    print(f"Minimum ASCII run length: {config.min_ascii_run_length}")
    print(f"Include ASCII spaces/tabs: {config.include_ascii_spaces}")
    print("Preserve line breaks: True")
    print(f"Processed txt files: {processed_count}")
    print(f"Failed txt files: {failed_count}")
    print(f"Deleted fragments: {deleted_count}")
    print(f"Report: {report_path}")

    return 1 if failed_count else 0


if __name__ == "__main__":
    raise SystemExit(main())
