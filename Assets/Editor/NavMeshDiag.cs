#if UNITY_EDITOR
using System.Linq;
using Unity.AI.Navigation;
using UnityEditor;
using UnityEngine;
using UnityEngine.AI;

// Tools > NavMesh Diagnostics (run while in Play mode, after the menu/lobby/level has loaded).
// Logs what the navmesh system actually contains so we can see why "Level Point: Not on navmesh" fires.
public static class NavMeshDiag
{
    [MenuItem("Tools/NavMesh Diagnostics")]
    public static void Run()
    {
        if (!Application.isPlaying)
        {
            Debug.LogWarning("[NavMeshDiag] Enter Play mode first, wait for the scene to finish loading, then run this.");
            return;
        }

        var tri = NavMesh.CalculateTriangulation();
        Debug.Log($"[NavMeshDiag] Triangulation: {tri.vertices.Length} vertices, {tri.indices.Length / 3} triangles");

        var surfaces = Object.FindObjectsByType<NavMeshSurface>(FindObjectsInactive.Include, FindObjectsSortMode.None);
        foreach (var s in surfaces)
        {
            Debug.Log($"[NavMeshDiag] Surface '{s.name}' enabled={s.isActiveAndEnabled} agentType={s.agentTypeID} " +
                      $"collect={s.collectObjects} useGeometry={s.useGeometry} layerMask={(int)s.layerMask} " +
                      $"hasData={(s.navMeshData != null)} dataPos={(s.navMeshData ? s.navMeshData.position.ToString() : "-")} " +
                      $"dataBounds={(s.navMeshData ? s.navMeshData.sourceBounds.ToString() : "-")}", s);
        }
        if (surfaces.Length == 0) Debug.LogWarning("[NavMeshDiag] No NavMeshSurface in the scene.");

        var mods = NavMeshModifier.activeModifiers;
        Debug.Log($"[NavMeshDiag] Active NavMeshModifiers: {mods.Count} " +
                  $"(area0={mods.Count(m => m.overrideArea && m.area == 0)}, area1={mods.Count(m => m.overrideArea && m.area == 1)}, " +
                  $"no override={mods.Count(m => !m.overrideArea)}, ignoreFromBuild={mods.Count(m => m.ignoreFromBuild)})");

        int colliders = mods.Sum(m => m.GetComponentsInChildren<Collider>(false).Length);
        int meshColliderNoMesh = mods.Sum(m => m.GetComponentsInChildren<MeshCollider>(false).Count(c => c.sharedMesh == null));
        Debug.Log($"[NavMeshDiag] Colliders under modifiers: {colliders}; MeshColliders with no mesh: {meshColliderNoMesh}");

        // Phase 2: can Unity collect sources at all from the same data the game uses?
        if (mods.Count > 0)
        {
            var root = mods[0].transform.root;
            foreach (bool onlyMarked in new[] { true, false })
            {
                var src = new System.Collections.Generic.List<NavMeshBuildSource>();
                NavMeshBuilder.CollectSources(root, -1, NavMeshCollectGeometry.PhysicsColliders, 0, false,
                    new System.Collections.Generic.List<NavMeshBuildMarkup>(), onlyMarked, src);
                Debug.Log($"[NavMeshDiag] CollectSources(root='{root.name}', PhysicsColliders, onlyMarked={onlyMarked}) -> {src.Count} sources " +
                          $"(types: {string.Join(", ", src.GroupBy(x => x.shape).Select(g => g.Key + "=" + g.Count()))})");
            }
            var sample = mods.SelectMany(m => m.GetComponentsInChildren<Collider>(false)).Take(5);
            foreach (var c in sample)
                Debug.Log($"[NavMeshDiag] sample collider '{c.name}' type={c.GetType().Name} enabled={c.enabled} " +
                          $"activeInHierarchy={c.gameObject.activeInHierarchy} layer={c.gameObject.layer} trigger={c.isTrigger} " +
                          $"bounds={c.bounds.size}", c);
        }

        var pts = Object.FindObjectsByType<LevelPoint>(FindObjectsSortMode.None);
        int hit = 0;
        foreach (var p in pts)
            if (NavMesh.SamplePosition(p.transform.position, out _, 0.5f, NavMesh.AllAreas)) hit++;
        Debug.Log($"[NavMeshDiag] LevelPoints on navmesh: {hit}/{pts.Length}");
    }
}
#endif
