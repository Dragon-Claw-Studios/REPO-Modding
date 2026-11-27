#!/usr/bin/env python3
"""
rip_fixer.py - repair an AssetRipper/Project Patcher export of R.E.P.O. (Assets/REPO).

The ripped game is never perfect. This tool fixes the known problems and keeps
your own assets pointing at the right vanilla assets across re-rips.

WHAT IT FIXES (run `fix` after EVERY rip - re-rips overwrite the files)
  1. WAV files with zeroed RIFF/data sizes     -> sounds (footsteps, UI, doors) are silent
  2. NavMeshModifier.m_AffectedAgents garbled  -> runtime navmesh comes out empty
  3. Placeholder ("dummy") shaders for TextMeshPro -> text renders dark/wrong
     (needs Window > TextMeshPro > Import TMP Essential Resources first)

COMMANDS (project root is auto-detected; everything is a dry run unless --apply)
    python Tools/RipFixer/rip_fixer.py fix [--apply]        # all three fixes above
    python Tools/RipFixer/rip_fixer.py rip-fix [--apply]    # only fixes 1 + 2
    python Tools/RipFixer/rip_fixer.py shader-fix [--apply] [--delete-stubs]   # only fix 3

KEEPING YOUR ASSETS LINKED ACROSS RE-RIPS (vanilla GUIDs change every rip)
    python Tools/RipFixer/rip_fixer.py snapshot [--name 2026-07]   # BEFORE deleting the old rip
    python Tools/RipFixer/rip_fixer.py remap --snapshot Tools/RipFixer/snapshots/<name>.json.gz [--apply]  # AFTER the new rip
    python Tools/RipFixer/rip_fixer.py scan                        # what your assets reference in Assets/REPO

  snapshot records guid -> asset path (and sub-object fileID -> class/name for YAML
  assets such as audio mixers) for everything under Assets/REPO. remap scans YOUR
  assets (everything under Assets except Assets/REPO) for GUIDs that no longer
  exist, finds the same path in the new rip, and rewrites the reference.

Typical re-rip workflow
    1. snapshot   2. delete Assets/REPO + re-run the patcher   3. import TMP Essentials
    4. fix --apply   5. remap --snapshot ... --apply (once your mod assets are in the project)

Only stdlib is used. Python 3.8+.
"""
import argparse
import gzip
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime

REF_RE = re.compile(
    r"\{fileID: (-?\d+), guid: ([0-9a-f]{32}), type: (\d)\}")
ANCHOR_RE = re.compile(r"^--- !u!(\d+) &(-?\d+)", re.M)
NAME_RE = re.compile(r"^\s{2}m_Name: ?(.*)$", re.M)

# Text/YAML asset types that can hold references.
YAML_EXTS = {
    ".prefab", ".asset", ".mat", ".unity", ".controller", ".anim", ".mixer",
    ".overridecontroller", ".playable", ".physicmaterial", ".physicsmaterial2d",
    ".flare", ".guiskin", ".rendertexture", ".cubemap", ".lighting", ".signal",
    ".brush", ".mask", ".spriteatlas", ".terrainlayer", ".preset",
}

REPO_REL = "Assets/REPO"   # the ripped game lives here; never modified


def find_project_root():
    here = os.path.abspath(os.path.dirname(__file__))
    d = here
    for _ in range(6):
        if os.path.isdir(os.path.join(d, "Assets")) and os.path.isdir(os.path.join(d, "ProjectSettings")):
            return d
        d = os.path.dirname(d)
    sys.exit("Could not find the Unity project root (Assets + ProjectSettings).")


def norm(p):
    return p.replace("\\", "/")


def read_guid(meta_path):
    with open(meta_path, "rb") as f:
        head = f.read(512).decode("utf-8", "ignore")
    m = re.search(r"^guid: ([0-9a-f]{32})", head, re.M)
    return m.group(1) if m else None


def sub_objects(path):
    """{fileID: [classID, name]} for a YAML asset, or {} if not YAML."""
    try:
        with open(path, "rb") as f:
            data = f.read().decode("utf-8", "ignore")
    except OSError:
        return {}
    if not data.startswith("%YAML"):
        return {}
    out = {}
    anchors = list(ANCHOR_RE.finditer(data))
    for i, m in enumerate(anchors):
        end = anchors[i + 1].start() if i + 1 < len(anchors) else len(data)
        block = data[m.end():end]
        nm = NAME_RE.search(block)
        out[m.group(2)] = [int(m.group(1)), nm.group(1).strip() if nm else ""]
    return out


def collect_rip(root, with_subobjects=True):
    """Scan Assets/REPO .meta files -> {guid: {path, subs}}."""
    base = os.path.join(root, REPO_REL)
    result = {}
    for dp, _dn, fn in os.walk(base):
        for f in fn:
            if not f.endswith(".meta"):
                continue
            mp = os.path.join(dp, f)
            ap = mp[:-5]
            if os.path.isdir(ap):
                continue  # folder metas: skip, not referenced by assets
            guid = read_guid(mp)
            if not guid:
                continue
            rel = norm(os.path.relpath(ap, base))
            entry = {"path": rel}
            if with_subobjects and os.path.splitext(ap)[1].lower() in YAML_EXTS:
                subs = sub_objects(ap)
                if subs:
                    entry["subs"] = subs
            result[guid] = entry
    return result


def iter_user_assets(root):
    """Yield YAML asset paths outside Assets/REPO."""
    assets = os.path.join(root, "Assets")
    skip = os.path.normcase(os.path.join(root, REPO_REL))
    for dp, dn, fn in os.walk(assets):
        if os.path.normcase(dp) == skip:
            dn[:] = []
            continue
        for f in fn:
            if os.path.splitext(f)[1].lower() in YAML_EXTS:
                yield os.path.join(dp, f)


def read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    if not raw.startswith(b"%YAML"):
        return None
    return raw.decode("utf-8")


# --------------------------------------------------------------------------
def cmd_snapshot(args, root):
    print("Scanning Assets/REPO ...")
    rip = collect_rip(root)
    name = args.name or datetime.now().strftime("%Y-%m-%d_%H%M")
    out_dir = os.path.join(root, "Tools", "RipFixer", "snapshots")
    os.makedirs(out_dir, exist_ok=True)
    out = os.path.join(out_dir, name + ".json.gz")
    with gzip.open(out, "wt", encoding="utf-8") as f:
        json.dump({"created": datetime.now().isoformat(), "assets": rip}, f, separators=(",", ":"))
    print(f"{len(rip)} assets recorded -> {out}")


def cmd_scan(args, root):
    rip = collect_rip(root, with_subobjects=False)
    counts = defaultdict(int)
    for p in iter_user_assets(root):
        txt = read_text(p)
        if txt is None:
            continue
        for m in REF_RE.finditer(txt):
            g = m.group(2)
            if g in rip:
                counts[g] += 1
    print(f"{len(counts)} distinct vanilla assets are referenced by your assets:\n")
    for g, n in sorted(counts.items(), key=lambda kv: -kv[1]):
        print(f"{n:6d}  {rip[g]['path']}")


def cmd_remap(args, root):
    opener = gzip.open if args.snapshot.endswith(".gz") else open
    with opener(args.snapshot, "rt", encoding="utf-8") as f:
        old = json.load(f)["assets"]
    print("Scanning current Assets/REPO ...")
    new = collect_rip(root)
    new_by_path = {v["path"]: g for g, v in new.items()}
    new_by_base = defaultdict(list)
    AUDIO_EXT = (".ogg", ".wav", ".mp3")      # AssetRipper may export the same clip as .ogg one rip, .wav the next
    new_by_audio_stem = defaultdict(list)
    for g, v in new.items():
        new_by_base[os.path.basename(v["path"]).lower()].append(g)
        if v["path"].lower().endswith(AUDIO_EXT):
            new_by_audio_stem[os.path.splitext(v["path"])[0].lower()].append(g)

    guid_map = {}      # old guid -> new guid | None
    reasons = {}       # old guid -> note
    def resolve(g):
        if g in guid_map:
            return guid_map[g]
        res = None
        if g in new:
            res = g
        elif g in old:
            p = old[g]["path"]
            if p in new_by_path:
                res, reasons[g] = new_by_path[p], "path"
            else:
                cands = new_by_base.get(os.path.basename(p).lower(), [])
                if not cands and p.lower().endswith(AUDIO_EXT):
                    cands = new_by_audio_stem.get(os.path.splitext(p)[0].lower(), [])   # same clip, other format
                if len(cands) == 1:
                    res, reasons[g] = cands[0], f"filename (moved to {new[cands[0]]['path']})"
                elif len(cands) > 1:
                    reasons[g] = f"AMBIGUOUS filename: {p} ({len(cands)} candidates)"
                else:
                    reasons[g] = f"MISSING in new rip: {p}"
        else:
            reasons[g] = "UNKNOWN guid (not in snapshot or new rip - already broken or non-REPO)"
        guid_map[g] = res
        return res

    def fix_fileid(old_guid, new_guid, fid):
        """Return the fileID to use in the new asset, or None if unresolvable."""
        o = old.get(old_guid, {}).get("subs", {})
        n = new[new_guid].get("subs", {})
        if not n:
            return fid  # non-YAML target (fbx, audio...) - ids are stable
        if fid == "100100000":
            return fid  # implicit prefab root id
        if fid in n and (old_guid == new_guid or fid not in o or o[fid] == n[fid]):
            return fid
        if fid in o:
            cls, nm = o[fid]
            cands = [k for k, v in n.items() if v[0] == cls and v[1] == nm]
            if len(cands) == 1:
                return cands[0]
            return None
        return fid  # unknown to snapshot: leave untouched

    stats = defaultdict(int)
    fixed_by = defaultdict(int)     # old vanilla asset path -> number of references rewritten
    fixed_in = defaultdict(int)     # user file -> number of references rewritten
    problems = defaultdict(set)   # message -> set of user files
    changed_files = 0
    for p in iter_user_assets(root):
        rel = norm(os.path.relpath(p, root))
        if any(x.lower() in rel.lower() for x in (args.exclude or [])):
            continue
        txt = read_text(p)
        if txt is None:
            continue

        def sub(m):
            fid, g, t = m.group(1), m.group(2), m.group(3)
            if g in new and g not in old:
                return m.group(0)        # guid valid in new rip, nothing known about old
            if g in new and g in old and old[g]["path"] == new[g]["path"]:
                ng = g
            elif g not in old and g not in new:
                if args.show_unknown:
                    problems["UNKNOWN guid " + g].add(rel)
                return m.group(0)
            else:
                ng = resolve(g)
            if ng is None:
                problems[reasons.get(g, "unresolved " + g)].add(rel)
                return m.group(0)
            nf = fix_fileid(g, ng, fid) if g in old else fid
            if nf is None:
                problems[f"sub-object {fid} of {old[g]['path']} not found by name in new rip"].add(rel)
                return m.group(0)
            if ng == g and nf == fid:
                return m.group(0)
            stats["refs_fixed"] += 1
            fixed_by[old[g]["path"] if g in old else g] += 1
            fixed_in[rel] += 1
            return "{fileID: %s, guid: %s, type: %s}" % (nf, ng, t)

        new_txt = REF_RE.sub(sub, txt)
        if new_txt != txt:
            changed_files += 1
            if args.apply:
                with open(p, "wb") as f:
                    f.write(new_txt.encode("utf-8"))
            if args.verbose:
                print("  fixed:", rel)

    print()
    print(f"{'APPLIED' if args.apply else 'DRY RUN'}: {stats['refs_fixed']} references in {changed_files} files "
          f"{'rewritten' if args.apply else 'would be rewritten'}.")
    if fixed_by:
        by_kind = defaultdict(int)
        for pth, n in fixed_by.items():
            by_kind[os.path.splitext(pth)[1].lower() or "?"] += n
        print()
        print("Rewritten references by target type: " +", ".join(f"{k}={v}" for k, v in sorted(by_kind.items(), key=lambda kv: -kv[1])))
        print("Most-rewritten vanilla assets:")
        for pth, n in sorted(fixed_by.items(), key=lambda kv: -kv[1])[:args.top]:
            print(f"  {n:5d}  {pth}")
        print("Files with the most rewrites:")
        for pth, n in sorted(fixed_in.items(), key=lambda kv: -kv[1])[:10]:
            print(f"  {n:5d}  {pth}")
    moved = [(g, r) for g, r in reasons.items() if r.startswith("filename")]
    if moved:
        print("\nMatched by filename only (path changed in new rip) - sanity check these:")
        for g, r in moved:
            print(f"  {old[g]['path']}  ->  {r}")
    if problems:
        print(f"\n{len(problems)} UNRESOLVED problem(s) - fix by hand (or copy the asset locally as DRA_*):")
        for msg, files in sorted(problems.items()):
            print(f"  * {msg}")
            for fl in sorted(files)[:5]:
                print(f"      in {fl}")
            if len(files) > 5:
                print(f"      ... and {len(files) - 5} more")
    if not args.apply:
        print("\nRe-run with --apply to write changes (commit/back up first).")


SHADER_NAME_RE = re.compile(r'^\s*Shader\s+"([^"]+)"', re.M)


def shader_name_and_stub(path):
    try:
        with open(path, "rb") as f:
            head = f.read(200000).decode("utf-8", "ignore")
    except OSError:
        return None, False
    m = SHADER_NAME_RE.search(head)
    return (m.group(1) if m else None), ("DummyShaderTextExporter" in head)


def cmd_shader_fix(args, root):
    """Re-point materials from AssetRipper's dummy shader stubs to real shaders.

    AssetRipper exports shaders it cannot decompile as stubs (marked with
    //DummyShaderTextExporter) that just sample _MainTex - e.g. all TextMeshPro
    shaders, which is why text renders dark/wrong. If a real shader with the same
    name exists elsewhere (Assets/TextMesh Pro after importing TMP Essential
    Resources, or a package in Library/PackageCache), this redirects every
    reference to it and (optionally) deletes the stub.
    """
    assets = os.path.join(root, "Assets")
    stubs = {}   # name -> (guid, path)
    real = {}    # name -> (guid, path)
    dirs = [assets, os.path.join(root, "Library", "PackageCache")]
    for base in dirs:
        for dp, _dn, fn in os.walk(base):
            for f in fn:
                if not f.endswith(".shader"):
                    continue
                sp = os.path.join(dp, f)
                mp = sp + ".meta"
                if not os.path.exists(mp):
                    continue
                guid = read_guid(mp)
                name, is_stub = shader_name_and_stub(sp)
                if not guid or not name:
                    continue
                if is_stub:
                    stubs[name] = (guid, sp)
                elif "Editor Resources" in sp.replace("\\", "/"):
                    continue          # editor-only internal copies
                elif name not in real or "Assets" in sp.replace("\\", "/").split("/Library/")[0] and "PackageCache" not in sp:
                    real[name] = (guid, sp)   # project copy wins over package copy
    fixable = {n: (stubs[n][0], real[n][0]) for n in stubs if n in real}
    unfixable = sorted(n for n in stubs if n not in real)
    print(f"{len(stubs)} dummy shader stubs found; {len(fixable)} have a real shader to point at.")
    for n, (_o, ng) in sorted(fixable.items()):
        print(f"   {n:55s} -> {os.path.relpath(real[n][1], root)}")
    if not fixable:
        print("Nothing to fix (already done, or TMP Essential Resources not imported yet: "
              "Window > TextMeshPro > Import TMP Essential Resources).")
    guid_map = {o: ng for (o, ng) in fixable.values()}
    changed = refs = 0
    if guid_map:
        pat = re.compile(r"(\{fileID: 4800000, guid: )(" + "|".join(guid_map) + r")(, type: 3\})")
        for dp, _dn, fn in os.walk(assets):
            for f in fn:
                if os.path.splitext(f)[1].lower() not in (".mat", ".asset", ".prefab", ".unity", ".shadervariants"):
                    continue
                p = os.path.join(dp, f)
                txt = read_text(p)
                if txt is None:
                    continue
                n_txt, n = pat.subn(lambda m: m.group(1) + guid_map[m.group(2)] + m.group(3), txt)
                if n:
                    refs += n
                    changed += 1
                    if args.apply:
                        with open(p, "wb") as fh:
                            fh.write(n_txt.encode("utf-8"))
        print()
        print(f"{'APPLIED' if args.apply else 'DRY RUN'}: {refs} shader references in {changed} files.")
        if args.apply and args.delete_stubs:
            for n in fixable:
                sp = stubs[n][1]
                for q in (sp, sp + ".meta"):
                    if os.path.exists(q):
                        os.remove(q)
            print(f"Deleted {len(fixable)} stub shaders (they come back on the next full re-rip: run this again).")
        elif not args.apply:
            print("Re-run with --apply (and --delete-stubs to remove the duplicate-named stubs).")
    if unfixable:
        print()
        print(f"Stubs with no real replacement (game-specific shaders whose source isn't public): {len(unfixable)}")
        for n in unfixable:
            print("   ", n)


# Known AssetRipper export bugs: (description, regex, replacement)
RIP_FIXES = [
    ("NavMeshModifier.m_AffectedAgents written as 'ffffff/f' or 'ffffff0f' (should be -1 = all agents). "
     "Unity reads it as an empty list, so no modifier affects any agent and the runtime navmesh comes out empty.",
     re.compile(r"^(\s+m_AffectedAgents: )ffffff(?:/f|0f)$", re.M), r"ffffffff"),
]


def fix_wav_headers(base, apply):
    """AssetRipper writes WAV files with RIFF size = 0 and data size = 0 (the header is never back-filled),
    so Unity imports them as empty/invalid clips and they play silence. Fill in both size fields."""
    import struct
    fixed = skipped = 0
    for dp, _dn, fn in os.walk(base):
        for f in fn:
            if not f.lower().endswith(".wav"):
                continue
            p = os.path.join(dp, f)
            with open(p, "rb") as fh:
                d = bytearray(fh.read())
            if len(d) < 44 or d[:4] != b"RIFF" or d[8:12] != b"WAVE":
                skipped += 1
                continue
            rsz = struct.unpack_from("<I", d, 4)[0]
            pos, data_pos = 12, None
            while pos + 8 <= len(d):
                cid, csz = struct.unpack_from("<4sI", d, pos)
                if cid == b"data":
                    data_pos = pos
                    break
                pos += 8 + csz + (csz & 1)
            if data_pos is None:
                skipped += 1
                continue
            dsz = struct.unpack_from("<I", d, data_pos + 4)[0]
            want_r, want_d = len(d) - 8, len(d) - data_pos - 8
            if rsz == want_r and dsz == want_d:
                continue
            fixed += 1
            if apply:
                struct.pack_into("<I", d, 4, want_r)
                struct.pack_into("<I", d, data_pos + 4, want_d)
                with open(p, "wb") as fh:
                    fh.write(d)
    return fixed, skipped


PREFABREF_HELPER = '''
	// RipFixer: in the Editor, mod prefabs inside a "Resources" folder are stored with their full asset path
	// ("Assets/<Mod>/Resources/level/x.prefab"), which Resources.Load can't resolve. Return the path relative to
	// the Resources folder instead so the game's path-based loading works when playing in the Editor.
	// The serialized string is untouched, so REPOLib/bundle exports behave exactly as before.
	private static string EditorResourcePath(string path){
		#if UNITY_EDITOR
		if(!string.IsNullOrEmpty(path) && path.StartsWith("Assets/", StringComparison.OrdinalIgnoreCase)){
			int index = path.IndexOf("/Resources/", StringComparison.OrdinalIgnoreCase);
			if(index >= 0){
				string relative = path.Substring(index + "/Resources/".Length);
				int extension = relative.LastIndexOf('.');
				return extension < 0 ? relative : relative.Substring(0, extension);
			}
		}
		#endif
		return path;
	}

'''


def patch_prefabref(root, apply):
    """Editor play-testing of mod levels: make PrefabRef paths loadable via Resources (see PREFABREF_HELPER)."""
    p = os.path.join(root, REPO_REL, "Game", "Scripts", "Assembly-CSharp", "PrefabRef.cs")
    if not os.path.exists(p):
        return "missing", 0
    with open(p, "rb") as fh:
        raw = fh.read()
    bom = raw.startswith(b"\xef\xbb\xbf")
    txt = raw.decode("utf-8-sig")
    if "EditorResourcePath" in txt:
        return "already patched", 0
    crlf = "\r\n" in txt
    t = txt.replace("\r\n", "\n")
    reps = [
        ('public string ResourcePath => bundle ? $"AssetBundles/{bundle.name}/{resourcePath}" : resourcePath;',
         'public string ResourcePath => bundle ? $"AssetBundles/{bundle.name}/{resourcePath}" : EditorResourcePath(resourcePath);'),
        ("cachedObject = Resources.Load<T>(resourcePath);",
         "cachedObject = Resources.Load<T>(EditorResourcePath(resourcePath));"),
        ("cachedPath = resourcePath;", "cachedPath = EditorResourcePath(resourcePath);"),
        ("	public string PrefabName => prefabName;", PREFABREF_HELPER + "	public string PrefabName => prefabName;"),
    ]
    n = 0
    for old, new in reps:
        if old not in t:
            return "pattern not found: " + old[:50], 0
        t = t.replace(old, new, 1)
        n += 1
    if apply:
        if crlf:
            t = t.replace("\n", "\r\n")
        with open(p, "wb") as fh:
            fh.write((b"\xef\xbb\xbf" if bom else b"") + t.encode("utf-8"))
    return "patched" if apply else "needs patch", n


def cmd_rip_fix(args, root):
    """Repair known AssetRipper export bugs in Assets/REPO (re-run after every re-rip)."""
    base = os.path.join(root, REPO_REL)
    counts = [0] * len(RIP_FIXES)
    files = [0] * len(RIP_FIXES)
    for dp, _dn, fn in os.walk(base):
        for f in fn:
            if os.path.splitext(f)[1].lower() not in (".prefab", ".unity", ".asset"):
                continue
            p = os.path.join(dp, f)
            txt = read_text(p)
            if txt is None:
                continue
            new = txt
            for i, (_d, rx, rep) in enumerate(RIP_FIXES):
                new, n = rx.subn(rep, new)
                if n:
                    counts[i] += n
                    files[i] += 1
            if new != txt and args.apply:
                with open(p, "wb") as fh:
                    fh.write(new.encode("utf-8"))
    status, _n = patch_prefabref(root, args.apply)
    print(f"[PrefabRef] editor play-testing of mod levels (Resources-relative paths in the Editor): {status}")
    wf, ws = fix_wav_headers(base, args.apply)
    print(f"[{'fixed' if args.apply else 'found'}] {wf} WAV files with zeroed RIFF/data size fields (AssetRipper bug; silent clips in Unity)"
          + (f" ({ws} unparseable skipped)" if ws else ""))
    for i, (d, _rx, _rep) in enumerate(RIP_FIXES):
        print(f"[{'fixed' if args.apply else 'found'}] {counts[i]} occurrences in {files[i]} files: {d}")
    if not args.apply:
        print("Re-run with --apply to write changes.")


def cmd_fix(args, root):
    """Run every known fix. Shader fix needs TMP Essential Resources imported."""
    print("=== AssetRipper bug fixes (WAV headers, NavMesh modifiers) ===")
    cmd_rip_fix(args, root)
    print()
    print("=== Shader placeholders -> real shaders ===")
    args.delete_stubs = True
    cmd_shader_fix(args, root)
    if not args.apply:
        print()
        print("Dry run only - re-run with --apply to write changes.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("snapshot"); s.add_argument("--name")
    sp.add_parser("scan")
    fx = sp.add_parser("fix", help="run all known fixes (WAV headers, navmesh modifiers, shader stubs)")
    fx.add_argument("--apply", action="store_true")
    sf = sp.add_parser("shader-fix", help="point materials at real shaders instead of AssetRipper stubs")
    sf.add_argument("--apply", action="store_true")
    sf.add_argument("--delete-stubs", action="store_true")
    rf = sp.add_parser("rip-fix", help="repair known AssetRipper export bugs")
    rf.add_argument("--apply", action="store_true")
    r = sp.add_parser("remap")
    r.add_argument("--snapshot", required=True)
    r.add_argument("--apply", action="store_true")
    r.add_argument("--show-unknown", action="store_true",
                   help="also list GUIDs not in the old/new rip (mostly your own assets, packages, built-ins)")
    r.add_argument("-v", "--verbose", action="store_true")
    r.add_argument("--top", type=int, default=25, help="how many most-rewritten vanilla assets to list")
    r.add_argument("--exclude", action="append", metavar="TEXT",
                   help="skip user files whose path contains TEXT (repeatable), e.g. --exclude \"Prefab Setup\"")
    args = ap.parse_args()
    root = find_project_root()
    {"snapshot": cmd_snapshot, "scan": cmd_scan, "remap": cmd_remap, "shader-fix": cmd_shader_fix, "rip-fix": cmd_rip_fix, "fix": cmd_fix}[args.cmd](args, root)


if __name__ == "__main__":
    main()
