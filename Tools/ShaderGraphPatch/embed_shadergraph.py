#!/usr/bin/env python3
"""
embed_shadergraph.py - create a local, patched copy of the Shader Graph package as an embedded package so that
Shader Graphs inside a chosen folder get the shader tag  DisableBatching=True.

Why
  Shader graphs that read the Object node (position/scale) break under dynamic batching: Unity merges small meshes on
  the CPU and resets each object's transform to identity, so the node returns position 0 / scale 1 for batched pieces
  (wall textures flicker/stretch depending on view and position). The fix is the shader tag DisableBatching=True, but
  Shader Graph has no setting for it.

The rule
  Any .shadergraph whose path contains a folder named  NoBatching  (any depth, case-insensitive) is compiled with
  DisableBatching=True. Put the graphs that use the Object node into such a folder, e.g.
      Assets/A - Dragonclaw/Shaders/NoBatching/StraightWallShader.shadergraph
  Move graphs in the Unity Project window (or move the .shadergraph together with its .meta) so GUIDs are kept, then
  right-click > Reimport so Unity regenerates the shader. Change the folder name with --folder-name.

  The tag is produced by the shader generator at import time; nothing is stored in your .shadergraph files, so if the
  embedded package is ever removed the graphs still open and compile - just without the tag.

What the script does (idempotent)
  1. Finds Library/PackageCache/com.unity.shadergraph@* (the version your manifest resolved).
  2. Copies it to Packages/com.unity.shadergraph, leaving out Samples~, Documentation~ and Tests (~25 MB, not ~300 MB).
  3. Removes the now-dangling "samples" entry from its package.json.
  4. Patches Editor/Generation/Processors/Generator.cs: after each target's setup, if the graph's asset path is inside a
     NoBatching folder, every SubShader gets disableBatchingTag = "True".
  5. Removes the older always-on patch from the Built-in Lit/Unlit sub-targets if it is present.

Usage (from anywhere; project root auto-detected)
    python Tools/ShaderGraphPatch/embed_shadergraph.py             # set up / update, report state
    python Tools/ShaderGraphPatch/embed_shadergraph.py --check     # only report the current state
    python Tools/ShaderGraphPatch/embed_shadergraph.py --force     # delete and recreate the embedded copy

New project / Unity upgrade: open the project once so Unity downloads the package into Library/PackageCache, close it,
run this script, reopen. After a Shader Graph version change, run it with --force to re-sync.
To undo: delete Packages/com.unity.shadergraph (Unity falls back to the registry package).
"""
import argparse
import glob
import json
import os
import re
import shutil
import sys

PKG = "com.unity.shadergraph"
SKIP_TOP = {"Samples~", "Documentation~", "Tests", "Tests.meta"}
GENERATOR = os.path.join("Editor", "Generation", "Processors", "Generator.cs")
TARGETS_DIR = os.path.join("Editor", "Generation", "Targets", "BuiltIn", "Editor", "ShaderGraph", "Targets")
OLD_PATCHED_FILES = ("BuiltInLitSubTarget.cs", "BuiltInUnlitSubTarget.cs")

FIELD_ANCHOR = "        readonly ReadOnlyCollection<TargetSetupContext> m_TargetContexts;\n"
CALL_ANCHOR = "                targetContexts[i].SetupFinalize();\n"
MARKER = "ApplyDisableBatchingFolderRule"

METHOD = '''
        // REPO modding: Shader Graphs inside a "{folder}" folder get DisableBatching=True. Object-node shaders break
        // under dynamic batching (the object matrix becomes identity). Nothing is stored in the graph asset.
        const string k_NoBatchFolderName = "{folder}";

        static void ApplyDisableBatchingFolderRule(TargetSetupContext context, GraphData graph)
        {
            if (context == null || context.subShaders == null || graph == null || string.IsNullOrEmpty(graph.assetGuid))
                return;
            string assetPath = AssetDatabase.GUIDToAssetPath(graph.assetGuid);
            if (string.IsNullOrEmpty(assetPath))
                return;
            string[] parts = assetPath.Replace('\\\\', '/').Split('/');
            bool inFolder = false;
            for (int p = 0; p < parts.Length - 1; p++)   // folders only, not the file name
            {
                if (string.Equals(parts[p], k_NoBatchFolderName, StringComparison.OrdinalIgnoreCase))
                {
                    inFolder = true;
                    break;
                }
            }
            if (!inFolder)
                return;
            for (int s = 0; s < context.subShaders.Count; s++)
            {
                var subShader = context.subShaders[s];
                if (string.IsNullOrEmpty(subShader.disableBatchingTag))
                {
                    subShader.disableBatchingTag = "True";
                    context.subShaders[s] = subShader;   // SubShaderDescriptor is a struct
                }
            }
        }
'''


def rel(path, root):
    try:
        return os.path.relpath(path, root)
    except ValueError:
        return path


def project_root():
    d = os.path.abspath(os.path.dirname(__file__))
    for _ in range(6):
        if os.path.isdir(os.path.join(d, "Assets")) and os.path.isdir(os.path.join(d, "ProjectSettings")):
            return d
        d = os.path.dirname(d)
    sys.exit("Unity project root not found.")


def read_text(path):
    with open(path, "rb") as fh:
        raw = fh.read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    crlf = "\r\n" in text
    return text.replace("\r\n", "\n"), bom, crlf


def write_text(path, text, bom, crlf):
    if crlf:
        text = text.replace("\n", "\r\n")
    with open(path, "wb") as fh:
        fh.write((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))


def patch_generator(pkg_dir, folder, apply):
    path = os.path.join(pkg_dir, GENERATOR)
    if not os.path.exists(path):
        return "FILE NOT FOUND"
    t, bom, crlf = read_text(path)
    if MARKER in t:
        m = re.search(r'k_NoBatchFolderName = "([^"]*)"', t)
        current = m.group(1) if m else None
        if current == folder:
            return f'already patched (folder "{current}")'
        if not apply:
            return f'patched for folder "{current}", differs from "{folder}" (re-run to update)'
        t = re.sub(r'(k_NoBatchFolderName = ")[^"]*(")', lambda mm: mm.group(1) + folder + mm.group(2), t, count=1)
        write_text(path, t, bom, crlf)
        return f'folder name updated to "{folder}"'
    if FIELD_ANCHOR not in t or CALL_ANCHOR not in t:
        return "ANCHOR NOT FOUND (Shader Graph source changed - patch needs updating)"
    if not apply:
        return "needs patch"
    t = t.replace(FIELD_ANCHOR, FIELD_ANCHOR + METHOD.replace("{folder}", folder), 1)
    t = t.replace(CALL_ANCHOR, CALL_ANCHOR + "                " + MARKER + "(targetContexts[i], graphData);\n", 1)
    write_text(path, t, bom, crlf)
    return "patched"


OLD_LINE_RE = re.compile(
    r"[ \t]*// REPO modding: Object-node shaders break under dynamic batching \(object matrix becomes identity\)\n"
    r"[ \t]*disableBatchingTag = \"True\",\n")


def remove_old_patch(pkg_dir, apply):
    out = []
    for fn in OLD_PATCHED_FILES:
        path = os.path.join(pkg_dir, TARGETS_DIR, fn)
        if not os.path.exists(path):
            continue
        t, bom, crlf = read_text(path)
        if OLD_LINE_RE.search(t):
            if apply:
                write_text(path, OLD_LINE_RE.sub("", t), bom, crlf)
            out.append((fn, "removed old always-on patch" if apply else "old always-on patch present"))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="only report the state")
    ap.add_argument("--force", action="store_true", help="delete and recreate the embedded copy")
    ap.add_argument("--folder-name", default="NoBatching", help='folder name that enables the tag (default "NoBatching")')
    ap.add_argument("--dest", help="(testing) embed into this folder instead of Packages/com.unity.shadergraph")
    args = ap.parse_args()

    root = project_root()
    dst = args.dest or os.path.join(root, "Packages", PKG)
    apply = not args.check

    if os.path.isdir(dst) and args.force and apply:
        shutil.rmtree(dst)

    if not os.path.isdir(dst):
        if not apply:
            print("Not embedded: " + rel(dst, root))
            return
        cached = sorted(glob.glob(os.path.join(root, "Library", "PackageCache", PKG + "@*")))
        if not cached:
            sys.exit("Shader Graph is not in Library/PackageCache yet. Open the project in Unity once, close it, then re-run.")
        src = cached[-1]
        top = os.path.abspath(src)
        shutil.copytree(src, dst, ignore=lambda d, names: [n for n in names if os.path.abspath(d) == top and n in SKIP_TOP])
        size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _dn, fn in os.walk(dst) for f in fn)
        print(f"Copied {os.path.basename(src)} -> {rel(dst, root)} ({size / 1e6:.1f} MB)")

    pj = os.path.join(dst, "package.json")
    if os.path.exists(pj) and apply:
        with open(pj, "r", encoding="utf-8-sig") as fh:
            data = json.load(fh)
        changed = data.pop("samples", None) is not None
        changed = (data.pop("_fingerprint", None) is not None) or changed
        if changed:
            with open(pj, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(data, fh, indent=2)
                fh.write("\n")
            print("Cleaned the embedded package.json ('samples' / '_fingerprint' removed).")

    status = patch_generator(dst, args.folder_name, apply)
    print(f"  Generator.cs: {status}")
    for fn, r in remove_old_patch(dst, apply):
        print(f"  {fn}: {r}")
    if status.startswith(("ANCHOR", "FILE")):
        sys.exit(1)


if __name__ == "__main__":
    main()
