#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

// Shader Graphs inside a "NoBatching" folder are compiled with DisableBatching=True (see the embedded Shader Graph
// patch, Tools/ShaderGraphPatch). Unity's import hash does NOT include the asset's folder, so moving a graph into or out
// of that folder leaves the old (stale) imported shader in place - and asset bundle exports then ship the stale shader.
// This forces a reimport whenever a .shadergraph moves into or out of a NoBatching folder.
//
// Tools > Reimport All Shader Graphs  forces a reimport of every Shader Graph outside Assets/REPO (use it after changing
// the patch or the folder name).
public class NoBatchingFolderReimport : AssetPostprocessor
{
    // Must match k_NoBatchFolderName in the patched Shader Graph package (embed_shadergraph.py --folder-name).
    const string FolderName = "NoBatching";

    static bool InNoBatchingFolder(string assetPath)
    {
        string[] parts = assetPath.Replace('\\', '/').Split('/');
        for (int i = 0; i < parts.Length - 1; i++)   // folders only
            if (string.Equals(parts[i], FolderName, StringComparison.OrdinalIgnoreCase))
                return true;
        return false;
    }

    static void OnPostprocessAllAssets(string[] imported, string[] deleted, string[] moved, string[] movedFrom)
    {
        List<string> reimport = null;
        for (int i = 0; i < moved.Length; i++)
        {
            if (!moved[i].EndsWith(".shadergraph", StringComparison.OrdinalIgnoreCase)) continue;
            if (InNoBatchingFolder(moved[i]) == InNoBatchingFolder(movedFrom[i])) continue;
            (reimport ??= new List<string>()).Add(moved[i]);
        }
        if (reimport == null) return;

        // Importing inside a postprocessor is not allowed, so do it on the next editor tick.
        EditorApplication.delayCall += () =>
        {
            foreach (string path in reimport)
            {
                Debug.Log("[NoBatching] Reimporting moved Shader Graph: " + path);
                AssetDatabase.ImportAsset(path, ImportAssetOptions.ForceUpdate);
            }
        };
    }

    [MenuItem("Tools/Reimport All Shader Graphs")]
    static void ReimportAll()
    {
        var paths = new List<string>();
        foreach (string file in Directory.GetFiles("Assets", "*.shadergraph", SearchOption.AllDirectories))
        {
            string p = file.Replace('\\', '/');
            if (p.StartsWith("Assets/REPO/", StringComparison.OrdinalIgnoreCase)) continue;
            paths.Add(p);
        }
        try
        {
            AssetDatabase.StartAssetEditing();
            foreach (string p in paths)
                AssetDatabase.ImportAsset(p, ImportAssetOptions.ForceUpdate);
        }
        finally
        {
            AssetDatabase.StopAssetEditing();
        }
        Debug.Log("[NoBatching] Reimported " + paths.Count + " Shader Graphs.");
    }
}
#endif
