#!/usr/bin/env python3
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml==6.0.3", "markdown-it-py==4.2.0"]
# ///
"""Read-only skill inventory and observed-use evidence. Never executes skill code."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import unquote, urlsplit

import yaml
from markdown_it import MarkdownIt

SKIP = {".git", ".venv", "venv", "node_modules", "__pycache__", ".cache"}
TEXT = {".md", ".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".json", ".yaml", ".yml", ".toml", ".txt"}
MANIFESTS = {"package.json", "package-lock.json", "pnpm-lock.yaml", "yarn.lock", "pyproject.toml", "uv.lock", "Pipfile", "Pipfile.lock", "requirements.txt", "Dockerfile", "bun.lock"}
DEP = re.compile(r"\b(?:gpt-[\w.-]+|claude-[\w.-]+|gemini-[\w.-]+|whisper[\w.-]*|npx|uvx|pipx|mcporter)\b|(?:--model|model\s*[:=]|\bimport\s|\bfrom\s\S+\s+import|\brequire\(|\bpip\s+install|\buv\s+run|\bnpm\s+(?:exec|install))")
MD = MarkdownIt("commonmark")


class UniqueLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node, deep=False):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in result:
            raise yaml.constructor.ConstructorError(None, None, "duplicate key", key_node.start_mark)
        result[key] = loader.construct_object(value_node, deep=deep)
    return result


UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def timestamp(value):
    if not isinstance(value, str):
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)
    except ValueError:
        return None


def absolute(value):
    return Path(os.path.abspath(Path(value).expanduser()))


def finding(kind, path, line=None, **detail):
    return dict(kind=kind, path=str(path), **({"line": line} if line else {}), **detail)


def walk(root, issues, seen=None):
    """Follow aliases but guard cycles; retain only caller-selected trees."""
    seen = set() if seen is None else seen
    try:
        real = root.resolve(strict=True)
        if real in seen:
            issues.append(finding("symlink_cycle", root))
            return
        seen = seen | {real}
        if root.is_file():
            yield root
        else:
            for child in sorted(root.iterdir()):
                if child.name not in SKIP:
                    yield from walk(child, issues, seen)
    except (OSError, RuntimeError) as error:
        issues.append(finding("broken_symlink" if root.is_symlink() else "unreadable_path", root, error=type(error).__name__))


def frontmatter(path, text, issues):
    lines = text.splitlines()
    if not lines or lines[0] != "---":
        issues.append(finding("missing_frontmatter", path, 1))
        return {}, text
    end = next((i for i in range(1, len(lines)) if lines[i] in {"---", "..."}), None)
    if end is None:
        issues.append(finding("unclosed_frontmatter", path, 1))
        return {}, text
    try:
        data = yaml.load("\n".join(lines[1:end]), Loader=UniqueLoader)
        if not isinstance(data, dict):
            raise ValueError("expected mapping")
    except (yaml.YAMLError, ValueError, TypeError) as error:
        mark = getattr(error, "problem_mark", None)
        issues.append(finding("invalid_frontmatter", path, mark.line + 2 if mark else 1, error=type(error).__name__))
        return {}, "\n".join(lines[end + 1:])
    for key in ("name", "description"):
        if not isinstance(data.get(key), str) or not data[key].strip():
            issues.append(finding("invalid_required_field", path, 1, field=key))
    name = data.get("name")
    if isinstance(name, str):
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name) or len(name) > 64:
            issues.append(finding("invalid_name", path, 1))
        if name != path.parent.name:
            issues.append(finding("directory_name_mismatch", path, 1, declared_name=name))
    # Unknown extension fields are retained for runtime-specific validation.
    return data, "\n".join(lines[end + 1:])


def links(path, text, issues):
    edges = []
    # Strip frontmatter without offset loss; code examples are ignored by the parser.
    lines = text.splitlines()
    if lines and lines[0] == "---":
        end = next((i for i in range(1, len(lines)) if lines[i] in {"---", "..."}), None)
        if end is not None:
            text = "\n" * (end + 1) + "\n".join(lines[end + 1:])
    for block in MD.parse(text):
        for token in block.children or []:
            if token.type not in {"link_open", "image"}:
                continue
            target = token.attrGet("href") or token.attrGet("src") or ""
            line = block.map[0] + 1 if block.map else None
            url = urlsplit(target)
            if url.scheme or url.netloc or not url.path:
                continue
            decoded = unquote(url.path)
            if any(char in decoded for char in ("$", "{", "}", "*", "<", ">")):
                issues.append(finding("dynamic_link_unchecked", path, line))
                continue
            dest = Path(decoded).expanduser()
            dest = dest if dest.is_absolute() else path.parent / dest
            edges.append({"from": str(path), "line": line, "to": str(absolute(dest)), "fragment_unchecked": bool(url.fragment)})
            try:
                exists = dest.exists()
            except (OSError, RuntimeError):
                exists = False
            if not exists:
                issues.append(finding("broken_local_link", path, line, target=decoded))
    return edges


def inventory(roots):
    issues, aliases = [], defaultdict(set)
    root_status = []
    for root in roots:
        root_status.append({"path": str(root), "exists": root.exists()})
        if not root.exists() and not root.is_symlink():
            continue
        for path in walk(root, issues):
            if path.name == "SKILL.md":
                aliases[str(path.resolve())].add(str(path))
    skills = []
    for canonical, paths in sorted(aliases.items()):
        path = Path(canonical)
        try:
            raw = path.read_bytes()
            text = raw.decode("utf-8")
        except (OSError, UnicodeError) as error:
            issues.append(finding("unreadable_skill", path, error=type(error).__name__))
            continue
        local = []
        data, body = frontmatter(path, text, local)
        files, dependencies, edges = [], [], []
        # Descendant SKILL.md files are indexed independently, not double-owned.
        for child in walk(path.parent, local):
            try:
                relative = child.relative_to(path.parent)
                if any((path.parent / Path(*relative.parts[:i]) / "SKILL.md").exists() for i in range(1, len(relative.parts))):
                    continue
                blob = child.read_bytes()
                files.append({"path": str(child), "sha256": hashlib.sha256(blob).hexdigest(), "bytes": len(blob)})
                if child.suffix not in TEXT and child.name not in MANIFESTS:
                    continue
                if len(blob) > 2_000_000:
                    local.append(finding("text_inspection_size_limit", child))
                    continue
                content = blob.decode("utf-8")
                if child.suffix == ".md":
                    edges.extend(links(child, content, local))
                if child.name in MANIFESTS or child.name.startswith("requirements"):
                    dependencies.append({"path": str(child), "kind": "manifest"})
                for n, line in enumerate(content.splitlines(), 1):
                    markers = sorted(set(m.group(0) for m in DEP.finditer(line)))
                    if markers:
                        dependencies.append({"path": str(child), "line": n, "kind": "dependency_hint", "markers": markers})
            except (OSError, UnicodeError, RuntimeError) as error:
                local.append(finding("unreadable_resource", child, error=type(error).__name__))
        digest = hashlib.sha256(json.dumps([(str(Path(f["path"]).relative_to(path.parent)), f["sha256"]) for f in files], ensure_ascii=False).encode()).hexdigest()
        skills.append({"id": canonical, "name": data.get("name") if isinstance(data.get("name"), str) else path.parent.name,
                       "aliases": sorted(paths), "sha256": hashlib.sha256(raw).hexdigest(), "tree_sha256": digest,
                       "body_lines": len(body.splitlines()), "body_chars": len(body), "description_chars": len(str(data.get("description", ""))),
                       "frontmatter_keys": sorted(str(k) for k in data), "reference_candidate": "references" in path.parts,
                       "files": files, "links": edges, "dependency_hints": dependencies, "issues": local})
    names, hashes = defaultdict(list), defaultdict(list)
    for skill in skills:
        names[skill["name"]].append(skill["id"])
        hashes[skill["sha256"]].append(skill["id"])
    return {"roots": root_status, "skills": skills, "issues": issues,
            "name_collisions": [dict(name=k, paths=v) for k, v in sorted(names.items()) if len(v) > 1],
            "identical_entrypoints": [dict(sha256=k, paths=v) for k, v in sorted(hashes.items()) if len(v) > 1]}


def events(record):
    """Yield structured requests only; a catalog or a shell-string mention is not use."""
    if record.get("skillName"):
        yield "rig_record", record["skillName"], record.get("usedAt"), None
        return
    msg = record.get("message", {})
    if record.get("type") == "assistant" and isinstance(msg, dict):
        for part in msg.get("content", []) if isinstance(msg.get("content"), list) else []:
            if not isinstance(part, dict) or part.get("type") != "tool_use":
                continue
            args = part.get("input") or {}
            if not isinstance(args, dict):
                continue
            if part.get("name") == "Skill" and isinstance(args.get("skill"), str):
                yield "skill_request", args["skill"], record.get("timestamp"), part.get("id")
            if part.get("name") == "Read" and isinstance(args.get("file_path"), str) and Path(args["file_path"]).name == "SKILL.md":
                yield "document_read_request", args["file_path"], record.get("timestamp"), part.get("id")
    payload = record.get("payload", {})
    if record.get("type") == "response_item" and isinstance(payload, dict) and payload.get("type") == "function_call" and str(payload.get("name", "")).lower() == "skill":
        try:
            args = payload.get("arguments", {})
            args = json.loads(args) if isinstance(args, str) else args
            if isinstance(args, dict) and isinstance(args.get("skill"), str):
                yield "skill_request", args["skill"], record.get("timestamp"), payload.get("call_id")
        except ValueError:
            pass


def usage(logs, session_roots, skills, since, until, excluded):
    paths, scan_issues = set(), []
    source_status = []
    for source in [*logs, *session_roots]:
        source_status.append({"path": str(source), "exists": source.exists()})
        if source.is_file():
            paths.add(source)
        elif source.is_dir():
            paths.update(p for p in walk(source, scan_issues) if p.suffix == ".jsonl")
    by_name, by_path = defaultdict(list), {}
    for skill in skills:
        by_name[skill["name"]].append(skill["id"])
        for path in [skill["id"], *skill["aliases"]]:
            by_path[path] = skill["id"]
    counts, samples, stats = Counter(), defaultdict(list), []
    seen = set()
    for path in sorted(paths):
        stat = {"path": str(path), "records": 0, "malformed": 0, "missing_event_time": 0, "structured_events_in_window": 0,
                "first_record_at": None, "last_record_at": None, "first_event_at": None, "last_event_at": None}
        stats.append(stat)
        if any(x in path.name for x in excluded):
            stat["excluded"] = True
            continue
        file_counts, file_samples, file_seen = Counter(), defaultdict(list), set()
        try:
            with path.open(encoding="utf-8") as stream:
                for line_no, line in enumerate(stream, 1):
                    try:
                        record = json.loads(line)
                        if not isinstance(record, dict):
                            raise ValueError("not an object")
                    except ValueError:
                        stat["malformed"] += 1
                        continue
                    stat["records"] += 1
                    sid = record.get("sessionId") or record.get("session_id")
                    if record.get("type") == "session_meta" and isinstance(record.get("payload"), dict):
                        sid = record["payload"].get("id") or record["payload"].get("session_id")
                    if sid and str(sid) in excluded:
                        stat["excluded"] = True
                        break
                    dt = timestamp(record.get("usedAt") or record.get("timestamp"))
                    if dt:
                        for key, func in (("first_record_at", min), ("last_record_at", max)):
                            stat[key] = func(stat[key], dt.isoformat()) if stat[key] else dt.isoformat()
                    for kind, target, at, event_id in events(record):
                        event_time = timestamp(at)
                        if not event_time:
                            stat["missing_event_time"] += 1
                            continue
                        for key, func in (("first_event_at", min), ("last_event_at", max)):
                            stat[key] = func(stat[key], event_time.isoformat()) if stat[key] else event_time.isoformat()
                        if not since <= event_time <= until:
                            continue
                        if not isinstance(target, str):
                            continue
                        origin = str(record.get("source", "session"))
                        dedup = (origin, "rig" if kind == "rig_record" else str(sid or path), kind, event_id or f"{target}:{at}")
                        if dedup in seen or dedup in file_seen:
                            continue
                        file_seen.add(dedup)
                        stat["structured_events_in_window"] += 1
                        match = by_name.get(target, [])
                        if kind == "document_read_request":
                            # Relative Read paths need the session cwd to be resolved.
                            dest = Path(target).expanduser()
                            if not dest.is_absolute() and record.get("cwd"):
                                dest = Path(record["cwd"]) / dest
                            match = [by_path[str(dest)]] if str(dest) in by_path else []
                        attribution = match[0] if len(match) == 1 else "ambiguous" if match else "unmapped"
                        key = (origin, kind, target, attribution)
                        file_counts[key] += 1
                        if len(file_samples[key]) < 5:
                            file_samples[key].append({"path": str(path), "line": line_no, "at": at})
        except (OSError, UnicodeError) as error:
            stat["read_error"] = type(error).__name__
        if not stat.get("excluded"):
            seen.update(file_seen)
            counts.update(file_counts)
            for key, evidence in file_samples.items():
                samples[key] = (samples[key] + evidence)[:5]
    return {"since": since.isoformat(), "until": until.isoformat(), "sources": source_status, "files": stats, "issues": scan_issues,
            "coverage": "structured observations only; no cross-source sum, success inference, or proof of non-use",
            "counts": [dict(source=k[0], kind=k[1], target=k[2], attribution=k[3], count=n, evidence=samples[k]) for k, n in sorted(counts.items())]}


def changes(previous, current):
    old = {s["id"]: s for s in previous["skills"]}
    new = {s["id"]: s for s in current["skills"]}
    return {"added": sorted(new.keys() - old.keys()), "removed_from_scope": sorted(old.keys() - new.keys()),
            "content_changed": sorted(k for k in old.keys() & new.keys() if old[k].get("tree_sha256") != new[k].get("tree_sha256")),
            "aliases_changed": sorted(k for k in old.keys() & new.keys() if old[k]["aliases"] != new[k]["aliases"]),
            "roots_changed": previous["roots"] != current["roots"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", action="append", type=absolute, help="Skill tree (repeatable; replaces defaults).")
    parser.add_argument("--usage-log", action="append", type=absolute, help="Rig JSONL (repeatable; replaces default).")
    parser.add_argument("--session-root", action="append", type=absolute, default=[], help="Explicit Codex/Claude JSONL file or tree.")
    parser.add_argument("--exclude-session", action="append", default=[], help="Maintenance/eval session filename substring or exact ID.")
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--until", help="ISO date or timestamp (UTC if no zone).")
    parser.add_argument("--previous", type=absolute)
    parser.add_argument("--out", required=True, type=absolute, help="New JSON file; existing files are preserved.")
    args = parser.parse_args()
    until = timestamp(args.until) if args.until else datetime.now(timezone.utc)
    if not until or args.days <= 0:
        parser.error("--until must be ISO format; --days must be positive")
    if args.out.exists():
        parser.error("--out already exists; choose a new snapshot path")
    roots = args.root or [base / part / "skills" for base in (Path.home(), Path.cwd()) for part in (".agents", ".claude", ".codex")]
    current = inventory(sorted(set(roots)))
    current.update(schema_version=1, generated_at=datetime.now(timezone.utc).isoformat())
    current["usage"] = usage(args.usage_log if args.usage_log is not None else [Path.home() / ".rig/usage.jsonl"], args.session_root,
                             current["skills"], until - timedelta(days=args.days), until, args.exclude_session)
    if args.previous:
        current["changes"] = changes(json.loads(args.previous.read_text()), current)
    # Exclusive creation also prevents a concurrent run from overwriting a result.
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(current, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    print(json.dumps({"out": str(args.out), "skills": len(current["skills"]), "issues": len(current["issues"]) + sum(len(s["issues"]) for s in current["skills"]),
                      "usage_groups": len(current["usage"]["counts"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
