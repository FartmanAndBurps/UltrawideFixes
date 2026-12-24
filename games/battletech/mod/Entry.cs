using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Reflection.Emit;
using System.Security.Cryptography;
using BattleTech.Rendering;
using BattleTech.Save;
using Harmony;
using UnityEngine;

namespace BattletechUltrawide
{
    public static partial class Entry
    {
        const string Id = "UltrawideFixes.Battletech";
        const string Choice = Id + ".ExplicitFullscreen";
        const BindingFlags Any = BindingFlags.Public | BindingFlags.NonPublic |
                                BindingFlags.Static | BindingFlags.Instance;
        static HarmonyInstance hooks;

        // Order is significant. Fingerprint the original managed bodies, including
        // their metadata operands, before registering any hook or touching prefs.
        sealed class Target
        {
            public readonly MethodInfo Original;
            readonly HarmonyMethod before, after, rewrite;

            public Target(string path, string prefix = null, string postfix = null,
                          string transpiler = null)
            {
                int split = path.LastIndexOf('.');
                var type = typeof(AdvancedGraphicsSettings).Assembly.GetType(
                    "BattleTech." + path.Substring(0, split), true);
                Original = type.GetMethod(path.Substring(split + 1), Any);
                if (Original == null) throw new MissingMethodException(path);
                before = Hook(prefix);
                after = Hook(postfix);
                rewrite = Hook(transpiler);
            }

            static HarmonyMethod Hook(string name)
            {
                if (name == null) return null;
                var method = typeof(Entry).GetMethod(name, Any);
                if (method == null) throw new MissingMethodException(name);
                return new HarmonyMethod(method);
            }

            public void Apply(HarmonyInstance instance)
            {
                instance.Patch(Original, before, after, rewrite);
            }

            public bool HasOwner(HarmonyInstance instance)
            {
                var info = instance.GetPatchInfo(Original);
                return info != null && info.Owners.Contains(Id);
            }
        }

        static Target[] Targets()
        {
            return new[] {
                new Target("Rendering.AdvancedGraphicsSettings.IsResolutionSupported", postfix: "Supported"),
                new Target("Rendering.AdvancedGraphicsSettings.GetSupportedResolutions", postfix: "Modes"),
                new Target("Rendering.AdvancedGraphicsSettings.GetResolutionFromString", prefix: "Parse"),
                new Target("UI.VideoSettingsModule.GetSupportedResolutionStrings", postfix: "Dropdown"),
                new Target("Rendering.TerrainTextures.CalculateTerrainSky", transpiler: "Terrain"),
                new Target("BinkMedia.BinkMediaPlayer.get_MediaTexture", transpiler: "NewTexture"),
                new Target("BinkMedia.BinkMediaPlayer.Play", prefix: "BeforePlay"),
                new Target("BinkMedia.BinkMediaPlayer.CleanupPlayer", postfix: "AfterClose"),
                new Target("UI.MainMenu.SetBGVideo", prefix: "Register"),
                new Target("UI.MainMenu.OnPooled", prefix: "Unregister"),
                new Target("Rendering.MenuCamera.Update", transpiler: "CameraVideo"),
                new Target("Rendering.MenuCamera.OnDisable", prefix: "Drop"),
                new Target("UI.VideoSettingsModule.SaveSettings", postfix: "RememberSelection")
            };
        }

        static bool Stock(Target[] targets)
        {
            var bytes = new List<byte>();
            foreach (var target in targets)
                bytes.AddRange(target.Original.GetMethodBody().GetILAsByteArray());
            using (var hash = SHA256.Create())
            {
                string key = BitConverter.ToString(hash.ComputeHash(bytes.ToArray()))
                    .Replace("-", "").ToLowerInvariant();
                return key == "4fd70070be3982f622a16aea078e26655c2178fffea2784481dc297572ecb9c8" ||
                       key == "a2f4582574074437a14712c53309858c41e5170f20eb4745e1141d361754569c";
            }
        }

        public static void Init(string modDir, string settingsJSON)
        {
            if (hooks != null) return;
            var cleanup = new List<string>();
            List<Resolution> stock;
            try { hooks = RegisterHooks(out stock, cleanup); }
            catch (Exception error)
            {
                cleanup.Insert(0, "Initialisation failed. " + error);
                Report(modDir, String.Join(Environment.NewLine, cleanup.ToArray()), false);
                throw;
            }

            // Global Mods off skips the loader without refreshing its history.
            // HBS caches this session's flag, but the confirmed next-launch
            // choice is in PlayerPrefs. Forget only our marker on normal exit.
            Application.quitting += () =>
            {
                try
                {
                    if (PlayerPrefs.GetInt("ModsEnabled", 1) == 0)
                        PlayerPrefs.DeleteKey(Choice);
                }
                catch (Exception error)
                {
                    Report(modDir, "Could not clear the fullscreen marker. " + error, true);
                }
            };

            try { Reconcile(stock); }
            catch (Exception error)
            {
                Report(modDir, "Resolution recovery failed. Hooks remain active. " + error, true);
            }
        }

        // Unity can suppress startup messages, including errors. Keep only the
        // latest failure, and never let diagnostic I/O replace a loader exception.
        static void Report(string modDir, string message, bool warning)
        {
            string text = "[BattletechUltrawide] " + message;
            try
            {
                if (!String.IsNullOrEmpty(modDir) && Path.IsPathRooted(modDir))
                    File.WriteAllText(Path.Combine(modDir, "BattletechUltrawide.last-error.log"),
                        DateTime.UtcNow.ToString("u") + " " + text + Environment.NewLine);
            }
            catch (Exception error) { text += " Diagnostic file unavailable. " + error.Message; }
            try
            {
                if (warning) Debug.LogWarning(text);
                else Debug.LogError(text);
            }
            catch (Exception) { /* The original exception takes precedence. */ }
        }

        static HarmonyInstance RegisterHooks(out List<Resolution> stock, List<string> cleanup)
        {
            var targets = Targets();
            if (!Stock(targets))
                throw new InvalidOperationException("[BattletechUltrawide] No hooks applied. " +
                    "Unsupported game methods. For v1.0.0 use Restore Original first. " +
                    "For other changes verify the original game files.");

            // A second assembly has its own static fields but shares Harmony's owner ID.
            // Do not enter rollback if an earlier copy or a failed cleanup owns a target.
            var instance = HarmonyInstance.Create(Id);
            bool stockModes = true;
            foreach (var target in targets)
            {
                var info = instance.GetPatchInfo(target.Original);
                if (info == null || info.Owners.Count == 0) continue;
                if (info.Owners.Contains(Id))
                    throw new InvalidOperationException("[BattletechUltrawide] Existing hooks on " +
                        target.Original.Name + ". Check for duplicate copies and restart the game.");
                // A peer can remove the widest row after stock sync. Its new widest
                // row is not reliable evidence that the game substituted a fallback.
                if (target.Original.Name == nameof(AdvancedGraphicsSettings.IsResolutionSupported) ||
                    target.Original.Name == nameof(AdvancedGraphicsSettings.GetSupportedResolutions))
                    stockModes = false;
            }
            stock = stockModes ? AdvancedGraphicsSettings.GetSupportedResolutions() : null;
            try
            {
                foreach (var target in targets) target.Apply(instance);
            }
            catch
            {
                Rollback(instance, targets, cleanup);
                throw;
            }
            return instance;
        }

        static void Rollback(HarmonyInstance instance, Target[] targets, List<string> cleanup)
        {
            // Harmony 1.2 UnpatchAll removes by patch method, which can be shared
            // by multiple owners. Rebuilding any one wrapper can also throw.
            foreach (var target in targets)
            {
                try
                {
                    if (target.HasOwner(instance))
                        instance.Unpatch(target.Original, HarmonyPatchType.All, Id);
                }
                catch (Exception error)
                {
                    cleanup.Add("Rollback error on " +
                        target.Original.Name + ": " + error);
                }
            }
            foreach (var target in targets)
            {
                try
                {
                    if (target.HasOwner(instance))
                        cleanup.Add("Incomplete rollback. Hook remains on " +
                            target.Original.Name + ". Restart the game.");
                }
                catch (Exception error)
                {
                    cleanup.Add("Cannot verify rollback on " +
                        target.Original.Name + ". Restart the game. " + error);
                }
            }
        }

        // Replacing this single null test leaves the size checks, forced updates
        // and the game's complete blit and mip generation path in place.
        static bool Missing(RenderTexture rt) { return !rt || !rt.IsCreated(); }

        static IEnumerable<CodeInstruction> Terrain(IEnumerable<CodeInstruction> instructions)
        {
            var code = new List<CodeInstruction>(instructions);
            if (code[1].opcode != OpCodes.Ldfld ||
                ((FieldInfo)code[1].operand).Name != "terrainSkyVisibilty" ||
                code[2].opcode != OpCodes.Ldnull ||
                !Calls(code[3], typeof(UnityEngine.Object), "op_Equality"))
                throw new InvalidOperationException("Unexpected terrain sky check");
            code[2].opcode = OpCodes.Nop;
            code[3].operand = typeof(Entry).GetMethod("Missing", Any);
            return code;
        }

        static bool Calls(CodeInstruction op, Type type, string method)
        {
            var info = op.operand as MethodInfo;
            return (op.opcode == OpCodes.Call || op.opcode == OpCodes.Callvirt) &&
                info != null && info.DeclaringType == type && info.Name == method;
        }

        static void RememberSelection()
        {
            var local = ActiveOrDefaultSettings.LocalSettings;
            // In exclusive fullscreen the reported desktop may still be the
            // previous mode. Use the validated choice just saved by the UI.
            if (!local.windowed && !String.IsNullOrEmpty(local.resolution))
            {
                foreach (var mode in AdvancedGraphicsSettings.GetSupportedResolutions())
                {
                    if (!IsWide(mode.width, mode.height) || Key(mode) != local.resolution) continue;
                    PlayerPrefs.SetString(Choice, local.monitorNumber + "/" + local.resolution);
                    return;
                }
            }
            PlayerPrefs.DeleteKey(Choice);
        }

        static void Reconcile(List<Resolution> stock)
        {
            var choice = PlayerPrefs.GetString(Choice, "");
            if (String.IsNullOrEmpty(choice)) return;
            var local = ActiveOrDefaultSettings.LocalSettings;
            if (local == null) return;

            // HBS replaces this list after Init. A stock-only Video save cannot
            // clear our marker and may leave Unity at the old fullscreen size.
            var prior = local.previouslyLoadedGameModStatusList;
            if (prior == null || !prior.Exists(item => item.name == "BattletechUltrawide" &&
                                                       item.enabled && !item.failedToLoad))
            {
                PlayerPrefs.DeleteKey(Choice);
                return;
            }

            // Match the viewport checked by UnityGameInstance. Linux can report
            // a larger desktop in currentResolution even in fullscreen.
            var viewport = new Resolution { width = Screen.width, height = Screen.height };
            if (stock == null || local.windowed || !Screen.fullScreen ||
                !IsWide(viewport.width, viewport.height) || local.resolution == Key(viewport) ||
                choice != local.monitorNumber + "/" + Key(viewport))
                return;
            var widest = StockFallback(stock, viewport);
            if (widest.width == 0 || local.resolution != Key(widest)) return;
            // HBS saves settings after updating its mod history. A write here
            // would block that save and persist the previous list instead.
            local.resolution = Key(viewport);
        }

        static Resolution StockFallback(List<Resolution> stock, Resolution native)
        {
            // Match UnityGameInstance.GetCurrentOrMaxSupportedScreenResolution.
            // It scans backwards. On Proton, 2560x1080 and 2560x1440 tie for
            // width, so choosing the first would miss the game's actual fallback.
            Resolution widest = default(Resolution);
            for (int i = stock.Count - 1; i >= 0; --i)
            {
                var row = stock[i];
                if (row.width == native.width && row.height == native.height) return default(Resolution);
                if (row.width > widest.width) widest = row;
            }
            return widest;
        }

        static void Supported(int w, int h, ref bool __result)
        {
            if (!__result && IsWide(w, h)) __result = true;
        }

        static bool IsWide(int w, int h)
        {
            return w >= 1280 && h >= 720 && (long)w * 9 == (long)h * 32;
        }

        static bool Valid(Resolution r)
        {
            return AdvancedGraphicsSettings.IsResolutionSupported(r.width, r.height);
        }

        static string Key(Resolution r)
        {
            return AdvancedGraphicsSettings.GetResolutionString(r.width, r.height);
        }

        static void Modes(List<Resolution> __result)
        {
            var native = Screen.currentResolution;
            if (!Valid(native)) return;
            foreach (var r in __result)
                if (r.width == native.width && r.height == native.height) return;
            __result.Add(native);
        }

        static bool Parse(string resolutionString, ref Resolution __result)
        {
            if (!String.IsNullOrEmpty(resolutionString)) return true;
            var native = Screen.currentResolution;
            if (!Valid(native)) return true;
            __result = native;
            return false;
        }

        static void Dropdown(List<string> __result)
        {
            var native = Screen.currentResolution;
            if (Valid(native) && !__result.Contains(Key(native))) __result.Add(Key(native));
        }
    }
}
