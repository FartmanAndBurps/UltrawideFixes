using System;
using System.Collections.Generic;
using System.Reflection;
using System.Reflection.Emit;
using BattleTech.BinkMedia;
using Harmony;
using UnityEngine;
using UnityEngine.UI;
using Object = UnityEngine.Object;

namespace BattletechUltrawide
{
    // A distinct type makes ownership unambiguous when the player is pooled.
    public sealed class Backdrop : Image { }

    public static partial class Entry
    {
        static readonly string[] Trimmed = {
            "Video/0-opening.bk2", "Video/1A-prologue.bk2", "Video/1A-setting.bk2",
            "Video/1B-betrayal.bk2", "Video/1C-coup.bk2", "Video/3-argo.bk2",
            "Video/4A-mastiff.bk2", "Video/4B-revolution.bk2", "Video/5-newgrange.bk2",
            "Video/6A-ambush.bk2", "Video/6B-armory.bk2", "Video/6C-ruin.bk2",
            "Video/7-capture.bk2", "Video/7-hostage.bk2", "Video/8-crash.bk2",
            "Video/9-finale.bk2"
        };

        static FieldInfo Field(Type type, string name)
        {
            var field = type.GetField(name, Any);
            if (field == null) throw new MissingFieldException(type.FullName, name);
            return field;
        }

        static readonly FieldInfo Media = Field(typeof(BinkMediaPlayer), "mediaImage");
        static readonly FieldInfo TargetTexture = Field(typeof(BinkMediaPlayer), "mediaTexture");
        static readonly FieldInfo Pointer = Field(typeof(BinkMediaPlayer), "our_cached_native_target_texture");

        static void BeforePlay(BinkMediaPlayer __instance)
        {
            var stale = (RenderTexture)TargetTexture.GetValue(__instance);
            if (!stale) return;
            Object.DestroyImmediate(stale);
            TargetTexture.SetValue(__instance, null);
        }

        // Attach only to creation, leaving the hot getter's successful reuse path
        // intact. The original branch to the return skips this insertion.
        static IEnumerable<CodeInstruction> NewTexture(IEnumerable<CodeInstruction> instructions)
        {
            int matches = 0;
            foreach (var op in instructions)
            {
                yield return op;
                if (!Calls(op, typeof(RawImage), "set_texture")) continue;
                matches++;
                yield return new CodeInstruction(OpCodes.Ldarg_0);
                foreach (string field in new[] { "mediaImage", "mediaTexture", "bink",
                                                   "VideoPath", "binkw", "binkh" })
                {
                    yield return new CodeInstruction(OpCodes.Ldarg_0);
                    yield return new CodeInstruction(OpCodes.Ldfld, Field(typeof(BinkMediaPlayer), field));
                }
                yield return new CodeInstruction(OpCodes.Call, typeof(Entry).GetMethod("FitMovie", Any));
            }
            if (matches != 1) throw new InvalidOperationException("Unexpected Bink target assignment");
        }

        static void ResetImage(RawImage image)
        {
            image.uvRect = new Rect(0, 0, 1, 1);
            image.rectTransform.anchorMin = Vector2.zero;
            image.rectTransform.anchorMax = Vector2.one;
            var parent = image.transform.parent;
            var backdrop = parent ? parent.GetComponent<Backdrop>() : null;
            if (backdrop) Object.DestroyImmediate(backdrop);
        }

        // The Linux Bink plugin caches up to 64 framebuffer attachments by GL
        // texture name. A second resize can recycle a name while the cached
        // framebuffer still targets the old storage. Only intervene on a hit.
        static readonly IntPtr[] Retired = new IntPtr[64];
        static int cursor;

        static void RefreshTarget(BinkMediaPlayer player, RenderTexture target)
        {
            var old = (IntPtr)Pointer.GetValue(player);
            Pointer.SetValue(player, IntPtr.Zero);
            if (old == IntPtr.Zero || Application.platform != RuntimePlatform.LinuxPlayer ||
                SystemInfo.graphicsDeviceType != UnityEngine.Rendering.GraphicsDeviceType.OpenGLCore)
                return;

            Retired[cursor] = old;
            cursor = (cursor + 1) % Retired.Length;
            if (!target.Create()) return;
            var id = target.GetNativeTexturePtr();
            if (Array.IndexOf(Retired, id) >= 0)
            {
                target.Release();
                // Hold only stale names through the end of this frame. Probe
                // with tiny allocations, never a sequence of full-size buffers.
                for (int i = 0; i < Retired.Length; i++)
                {
                    var slot = new RenderTexture(1, 1, 0, RenderTextureFormat.ARGB32);
                    if (!slot.Create() || Array.IndexOf(Retired, slot.GetNativeTexturePtr()) < 0)
                    {
                        Object.DestroyImmediate(slot);
                        break;
                    }
                    Object.Destroy(slot);
                }
                if (!target.Create()) return;
                id = target.GetNativeTexturePtr();
            }
            Pointer.SetValue(player, id);
        }

        static void FitMovie(BinkMediaPlayer player, RawImage image, RenderTexture target,
                             IntPtr handle, string path, float width, float height)
        {
            RefreshTarget(player, target);
            if (handle == IntPtr.Zero || !image) return;
            int w = target.width, h = target.height;
            if (!(width > 0 && height > 0 && w > 0 && h > 0) ||
                (width == 640 && height == 480 && path == "Video/placeholder.bk2"))
            {
                ResetImage(image);
                return;
            }
            bool trim = width == 1920 && height == 1080 && Array.IndexOf(Trimmed, path) >= 0;
            if (trim) height = 820;
            image.uvRect = trim ? new Rect(0, 130f/1080, 1, 820f/1080) : new Rect(0, 0, 1, 1);
            var parent = image.transform.parent;
            // Unity permits only one Graphic on this object. Preserve a foreign
            // graphic and still fit the movie if there is nowhere to add a backing.
            if (parent && !parent.GetComponent<Graphic>())
            {
                var backing = parent.gameObject.AddComponent<Backdrop>();
                if (backing)
                {
                    backing.hideFlags = HideFlags.DontSave;
                    backing.raycastTarget = false;
                    backing.color = Color.black;
                }
            }
            float scale = Mathf.Min(w / width, h / height);
            var margin = new Vector2((1 - width * scale / w) * .5f, (1 - height * scale / h) * .5f);
            image.rectTransform.anchorMin = margin;
            image.rectTransform.anchorMax = Vector2.one - margin;
        }

        static void AfterClose(BinkMediaPlayer __instance)
        {
            Pointer.SetValue(__instance, IntPtr.Zero);
            var image = (RawImage)Media.GetValue(__instance);
            if (!image) return;
            image.texture = null;
            ResetImage(image);
        }
    }
}
