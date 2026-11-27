#if UNITY_EDITOR
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;
using UnityEngine.Audio;

// Tools > Audio Diagnostics   : run in Play mode (e.g. in a level, after footsteps failed to play).
// Tools > UI Diagnostics      : run in Play mode WHILE the broken ESC menu state is showing (mouse visible, no UI).
public static class AudioMenuDiag
{
    [MenuItem("Tools/Audio Diagnostics")]
    public static void Audio()
    {
        if (!Application.isPlaying) { Debug.LogWarning("[AudioDiag] Enter Play mode first."); return; }
        var am = AudioManager.instance;
        Debug.Log($"[AudioDiag] AudioManager.instance = {(am ? am.name : "NULL")}; listeners={Object.FindObjectsByType<AudioListener>(FindObjectsSortMode.None).Length}; " +
                  $"AudioListener.pause={AudioListener.pause} volume={AudioListener.volume}; AudioSettings.outputSampleRate={AudioSettings.outputSampleRate}; " +
                  $"driver={AudioSettings.GetConfiguration().speakerMode}");
        if (!am) return;
        Debug.Log($"[AudioDiag] SoundsParent={(am.SoundsParent ? am.SoundsParent.name + " activeInHierarchy=" + am.SoundsParent.gameObject.activeInHierarchy + " children=" + am.SoundsParent.childCount : "NULL")}");

        var prefabs = new (string, GameObject)[] {
            ("Default", am.AudioDefault), ("HighFalloff", am.AudioHighFalloff), ("Footstep", am.AudioFootstep),
            ("MaterialImpact", am.AudioMaterialImpact), ("Cutscene", am.AudioCutscene), ("AmbienceBreaker", am.AudioAmbienceBreaker),
            ("LowFalloff", am.AudioLowFalloff), ("Global", am.AudioGlobal), ("HigherFalloff", am.AudioHigherFalloff),
            ("Attack", am.AudioAttack), ("Persistent", am.AudioPersistent) };
        foreach (var (n, p) in prefabs)
        {
            if (!p) { Debug.LogWarning($"[AudioDiag] prefab {n} is NULL"); continue; }
            var src = p.GetComponent<AudioSource>();
            var comps = string.Join(",", p.GetComponents<Component>().Select(c => c ? c.GetType().Name : "MISSING"));
            Debug.Log($"[AudioDiag] prefab {n}: activeSelf={p.activeSelf} AudioSource={(src ? "yes enabled=" + src.enabled + " group=" + (src.outputAudioMixerGroup ? src.outputAudioMixerGroup.name : "NONE") : "NO")} components=[{comps}]");
        }

        // Live test: instantiate the Footstep prefab the same way Sound.Play does and try to play a real clip.
        var clip = Resources.FindObjectsOfTypeAll<AudioClip>().FirstOrDefault(c => c.name.ToLower().Contains("footstep") && c.length > 0.05f)
                   ?? Resources.FindObjectsOfTypeAll<AudioClip>().FirstOrDefault(c => c.length > 0.05f);
        foreach (var (n, p) in prefabs.Where(x => x.Item2 && (x.Item1 == "Default" || x.Item1 == "Footstep")))
        {
            var go = Object.Instantiate(p, Camera.main ? Camera.main.transform.position : Vector3.zero, Quaternion.identity, am.SoundsParent);
            var s = go.GetComponent<AudioSource>();
            Debug.Log($"[AudioDiag] live {n}: instantiated activeInHierarchy={go.activeInHierarchy} isActiveAndEnabled={(s ? s.isActiveAndEnabled : false)} clipLoaded={(clip ? clip.name + " state=" + clip.loadState : "none")}");
            if (s && clip) { s.clip = clip; s.volume = 1f; s.spatialBlend = 0f; s.Play(); Debug.Log($"[AudioDiag] live {n}: isPlaying={s.isPlaying} mixerGroup={(s.outputAudioMixerGroup ? s.outputAudioMixerGroup.name : "NONE")}"); }
            Object.Destroy(go, 3f);
        }

        var playing = Object.FindObjectsByType<AudioSource>(FindObjectsSortMode.None).Where(a => a.isPlaying).ToList();
        Debug.Log($"[AudioDiag] AudioSources playing now: {playing.Count}; by mixer group: " +
                  string.Join(", ", playing.GroupBy(a => a.outputAudioMixerGroup ? a.outputAudioMixerGroup.name : "none").Select(g => g.Key + "=" + g.Count())));
    }

    [MenuItem("Tools/UI Diagnostics")]
    public static void UI()
    {
        if (!Application.isPlaying) { Debug.LogWarning("[UIDiag] Enter Play mode first."); return; }
        Debug.Log($"[UIDiag] Time.timeScale={Time.timeScale}; cursor visible={Cursor.visible} lock={Cursor.lockState}; cameras={Camera.allCamerasCount}");
        foreach (var cam in Camera.allCameras)
            Debug.Log($"[UIDiag] camera '{cam.name}' enabled={cam.enabled} depth={cam.depth} cullingMask={cam.cullingMask} target={(cam.targetTexture ? cam.targetTexture.name : "screen")}", cam);
        var canvases = Object.FindObjectsByType<Canvas>(FindObjectsInactive.Include, FindObjectsSortMode.None);
        Debug.Log($"[UIDiag] Canvases: {canvases.Length}");
        foreach (var c in canvases.Where(c => c.isRootCanvas).OrderBy(c => c.sortingOrder))
            Debug.Log($"[UIDiag] canvas '{c.name}' activeInHierarchy={c.gameObject.activeInHierarchy} enabled={c.enabled} mode={c.renderMode} " +
                      $"order={c.sortingOrder} camera={(c.worldCamera ? c.worldCamera.name : "none")} children={c.transform.childCount} " +
                      $"graphics={c.GetComponentsInChildren<UnityEngine.UI.Graphic>(false).Length}", c);
        var pages = Object.FindObjectsByType<MenuPage>(FindObjectsInactive.Include, FindObjectsSortMode.None);
        Debug.Log($"[UIDiag] MenuPage objects: {pages.Length}: " + string.Join(", ", pages.Select(p => p.name + (p.gameObject.activeInHierarchy ? "(active)" : "(inactive)"))));
        var missing = Object.FindObjectsByType<Transform>(FindObjectsInactive.Include, FindObjectsSortMode.None)
            .Where(t => t.GetComponents<Component>().Any(c => c == null)).Select(t => t.name).Distinct().Take(15);
        Debug.Log("[UIDiag] Objects with MISSING scripts (first 15): " + string.Join(", ", missing));
    }
}
#endif
