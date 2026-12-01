#!/usr/bin/env python3
"""Prepare the Kyverno overlays in one ring from a pinned GitOps checkout."""

import argparse
from io import BytesIO
import json
from pathlib import Path
import re
import tarfile

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode


KUSTOMIZATION = "kustomization.yaml"
GENERATOR = "kyverno-helm-generator.yaml"
UPSTREAM = "reg.kyverno.io/kyverno/"
KONFLUX = "quay.io/konflux-ci/kyverno/"
IMAGES = {
    "kyverno": "kyverno",
    "kyvernopre": "kyverno-init",
    "background-controller": "kyverno-background",
    "cleanup-controller": "kyverno-cleanup",
    "kyverno-cli": "kyverno-cli",
}


def mapping(node):
    if not isinstance(node, MappingNode):
        raise ValueError("expected a YAML mapping")
    fields = {}
    for key, value in node.value:
        if not isinstance(key, ScalarNode) or key.value in fields:
            raise ValueError("expected unique YAML field names")
        fields[key.value] = value
    return fields


def value(node):
    if not isinstance(node, ScalarNode):
        raise ValueError("expected a YAML scalar")
    return node.value


def replace_scalars(source, replacements):
    edits = []
    for node, new in replacements:
        previous = value(node)
        start, end = node.start_mark.index, node.end_mark.index
        literal = source[start:end]
        if literal not in {previous, f"'{previous}'", f'"{previous}"'}:
            raise ValueError("expected an unanchored scalar")
        if previous != new or node.tag != "tag:yaml.org,2002:str":
            edits.append((start, end, json.dumps(new)))
    for start, end, literal in sorted(edits, reverse=True):
        source = source[:start] + literal + source[end:]
    return source


def update_images(source, tag):
    fields = mapping(yaml.compose(source))
    images = fields.get("images")
    if not isinstance(images, SequenceNode):
        raise ValueError("missing images list")
    to_update = {}
    for image in images.value:
        entry = mapping(image)
        name = value(entry["name"])
        if not name.startswith(UPSTREAM) or name[len(UPSTREAM):] not in IMAGES:
            continue
        expected = KONFLUX + IMAGES[name[len(UPSTREAM):]]
        if name in to_update or value(entry["newName"]) != expected or "digest" in entry:
            raise ValueError(f"unexpected or duplicate override for {name}")
        to_update[name] = entry["newTag"]
    if to_update.keys() != {UPSTREAM + name for name in IMAGES}:
        raise ValueError("expected all five Kyverno image overrides")
    return replace_scalars(source, [(node, tag) for node in to_update.values()])


def update_chart(source, version):
    fields = mapping(yaml.compose(source))
    if value(fields["kind"]) != "HelmChartInflationGenerator" or value(fields["name"]) != "kyverno":
        raise ValueError("expected a Kyverno HelmChartInflationGenerator")
    return replace_scalars(source, [(fields["version"], version)])


def prepare(checkout, ring, tag, version):
    ring_path = checkout.resolve(strict=True) / "components" / "kyverno" / "rings" / ring
    if ring_path.resolve(strict=True) != ring_path or not ring_path.is_dir():
        raise ValueError(f"{ring}: expected a real ring directory")
    directories = [ring_path / "base"] if ring == "ring-0" else sorted(
        p for p in ring_path.iterdir() if p.name != "base" and (p.is_dir() or p.is_symlink())
    )
    files = {}
    targets = []
    for overlay in directories:
        try:
            kustomization, generator = overlay / KUSTOMIZATION, overlay / GENERATOR
            if any(p.is_symlink() for p in (overlay, kustomization, generator)):
                raise ValueError("symlinks are unsupported")
            if ring != "ring-0" and not kustomization.exists() and not generator.exists():
                continue
            if ring != "ring-0" and not generator.exists() and kustomization.is_file():
                existing = yaml.safe_load(kustomization.read_text(encoding="utf-8"))
                if isinstance(existing, dict) and set(existing) <= {"apiVersion", "kind", "resources"} and existing.get("resources") == []:
                    continue
            updated_kustomization = update_images(kustomization.read_text(encoding="utf-8"), tag)
            updated_generator = update_chart(generator.read_text(encoding="utf-8"), version)
            targets.append(overlay.name)
            files[f"{overlay.name}/{KUSTOMIZATION}"] = updated_kustomization
            files[f"{overlay.name}/{GENERATOR}"] = updated_generator
        except (OSError, KeyError, ValueError, yaml.YAMLError) as error:
            raise ValueError(f"{ring}/{overlay.name}: {error}") from error
    if not targets:
        raise ValueError(f"{ring}: no Kyverno overlays discovered")
    return targets, files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkout", required=True, type=Path)
    parser.add_argument("--ring", required=True, choices=[f"ring-{n}" for n in range(5)])
    parser.add_argument("--image-tag", required=True)
    parser.add_argument("--chart-version", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.image_tag):
        parser.error("expected a full SHA image tag")
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+(?:[-+][0-9A-Za-z.+-]+)?", args.chart_version):
        parser.error("expected a Helm chart version")
    try:
        targets, files = prepare(args.checkout, args.ring, args.image_tag, args.chart_version)
        with args.output.open("xb") as output, tarfile.open(fileobj=output, mode="w:gz") as archive:
            for path, data in sorted(files.items()):
                encoded = data.encode()
                info = tarfile.TarInfo(path)
                info.size = len(encoded)
                info.mode = 0o644
                archive.addfile(info, BytesIO(encoded))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps({"ring": args.ring, "targets": targets}))


if __name__ == "__main__":
    main()
