using System;
using System.Collections.Generic;
using System.Reflection;
using BattleTech.Rendering;
using BattleTech.UI;
using Harmony;
using UnityEngine;
using UnityEngine.UI;
using UnityEngine.Video;
using Object = UnityEngine.Object;

namespace BattletechUltrawide
{
    public sealed class Artwork : RawImage
    {
        protected override void OnPopulateMesh(VertexHelper mesh)
        {
            base.OnPopulateMesh(mesh);
            if (Entry.Unavailable || mesh.currentVertCount != 4) return;
            UIVertex bl = default(UIVertex), tl = bl, tr = bl, br = bl;
            mesh.PopulateUIVertex(ref bl, 0);
            mesh.PopulateUIVertex(ref tl, 1);
            mesh.PopulateUIVertex(ref tr, 2);
            mesh.PopulateUIVertex(ref br, 3);
            mesh.Clear();
            // Twelve smoothstep intervals per edge, one sharp centre quad.
            // 5% of the 16:9 image height is 9/320 of its width.
            for (int i = 0; i <= 25; ++i)
            {
                float t = (i <= 12 ? i : 25 - i) / 12f;
                float u = t * (9f / 320);
                if (i > 12) u = 1 - u;
                Color32 tint = bl.color;
                tint.a = (byte)(tint.a * (t * t * (3 - 2 * t)) + .5f);
                mesh.AddVert(Vector3.Lerp(bl.position, br.position, u), tint, Vector2.Lerp(bl.uv0, br.uv0, u));
                mesh.AddVert(Vector3.Lerp(tl.position, tr.position, u), tint, Vector2.Lerp(tl.uv0, tr.uv0, u));
                if (i == 0) continue;
                int j = 2 * (i - 1);
                mesh.AddTriangle(j, j + 1, j + 3);
                mesh.AddTriangle(j + 3, j + 2, j);
            }
        }
    }

    public static partial class Entry
    {
        static readonly FieldInfo Player = Field(typeof(MainMenu), "bgVideoPlayer");
        static readonly FieldInfo Standard = Field(typeof(MainMenu), "wideBgVideo");
        static readonly FieldInfo Wide = Field(typeof(MainMenu), "ultraWideBgVideo");
        static VideoPlayer owner;
        static VideoClip standard, wide;
        static RawImage front, back;
        static RenderTexture surface, scratch;
        static Material blur;
        static int width, height, direction, radius;
        static long lastFrame;
        internal static bool Unavailable { get; private set; }

        static void Register(MainMenu __instance)
        {
            var player = (VideoPlayer)Player.GetValue(__instance);
            if (!ReferenceEquals(player, owner)) Drop();
            owner = player;
            standard = (VideoClip)Standard.GetValue(__instance);
            wide = (VideoClip)Wide.GetValue(__instance);
        }

        static void Unregister(MainMenu __instance)
        {
            if (!ReferenceEquals(Player.GetValue(__instance), owner)) return;
            Drop();
            owner = null;
            standard = wide = null;
        }

        static void Hide(RawImage layer)
        {
            if (!layer) return;
            layer.texture = null;
            layer.gameObject.SetActive(false);
            Object.Destroy(layer.gameObject);
        }

        static void Release(RenderTexture target)
        {
            if (!target) return;
            target.Release();
            Object.Destroy(target);
        }

        static void Drop()
        {
            if (width == 0) return;
            Hide(front);
            Hide(back);
            front = back = null;
            Release(surface);
            Release(scratch);
            surface = scratch = null;
            if (blur) Object.Destroy(blur);
            blur = null;
            Unavailable = false;
            width = height = 0;
            if (owner) owner.renderMode = VideoRenderMode.CameraFarPlane;
        }

        static RawImage Layer(Type type)
        {
            var go = new GameObject("UWF Menu", typeof(RectTransform));
            go.layer = owner.gameObject.layer;
            var layer = (RawImage)go.AddComponent(type);
            layer.raycastTarget = false;
            var rect = layer.rectTransform;
            rect.SetParent(owner.transform.parent, false);
            rect.anchorMin = Vector2.zero;
            rect.anchorMax = Vector2.one;
            rect.anchoredPosition = rect.sizeDelta = Vector2.zero;
            return layer;
        }

        static void Layout(int w, int h)
        {
            if (!front)
            {
                back = Layer(typeof(RawImage));
                back.color = Color.black;
                front = Layer(typeof(Artwork));
                lastFrame = -1;
            }
            width = w;
            height = h;
            float fraction = 16f * h / (9f * w);
            float margin = (1 - fraction) * .5f;
            front.rectTransform.anchorMin = new Vector2(margin, 0);
            front.rectTransform.anchorMax = new Vector2(1 - margin, 1);
            back.uvRect = new Rect(0, margin, 1, fraction);
        }

        static RenderTexture Buffer()
        {
            return new RenderTexture(48, 27, 0, RenderTextureFormat.ARGB32) {
                filterMode = FilterMode.Bilinear, wrapMode = TextureWrapMode.Clamp,
                hideFlags = HideFlags.DontSave
            };
        }

        static void Fallback()
        {
            Unavailable = true;
            back.texture = null;
            back.color = Color.black;
            front.SetVerticesDirty();
        }

        static void Pass(float size)
        {
            blur.SetFloat(radius, size);
            blur.SetVector(direction, new Vector4(1, 0, 0, 0));
            Graphics.Blit(surface, scratch, blur, 0);
            blur.SetVector(direction, new Vector4(0, 1, 0, 0));
            Graphics.Blit(scratch, surface, blur, 0);
        }

        static void Filter(Texture video, long frame)
        {
            if (Unavailable) return;
            if (!blur)
            {
                var shader = Shader.Find("Hidden/BT-Blur");
                if (!shader || !shader.isSupported) { Fallback(); return; }
                blur = new Material(shader);
                direction = Shader.PropertyToID("_Direction");
                radius = Shader.PropertyToID("_BlurSize");
                surface = Buffer();
                scratch = Buffer();
            }
            if (!surface.IsCreated() || !scratch.IsCreated())
            {
                lastFrame = -1;
                if ((!surface.IsCreated() && !surface.Create()) ||
                    (!scratch.IsCreated() && !scratch.Create())) { Fallback(); return; }
            }
            if (frame == lastFrame) return;
            var saved = RenderTexture.active;
            try
            {
                Graphics.Blit(video, surface);
                Pass(1.25f);
                Pass(2.75f);
            }
            finally { RenderTexture.active = saved; }
            lastFrame = frame;
            if (ReferenceEquals(back.texture, surface)) return;
            back.texture = surface;
            back.color = new Color(.55f, .55f, .55f, 1);
        }

        static void SwitchClip(VideoClip clip)
        {
            if (ReferenceEquals(owner.clip, clip)) return;
            bool resume = owner.isPlaying;
            owner.clip = clip;
            if (resume) owner.Play();
        }

        // Keep camera setup and the entire stock video branch. Replace only the
        // predicate guarding that branch, after MenuCamera.get_video.
        static IEnumerable<CodeInstruction> CameraVideo(IEnumerable<CodeInstruction> instructions)
        {
            bool video = false;
            int matches = 0;
            foreach (var op in instructions)
            {
                if (video && Calls(op, typeof(Object), "op_Implicit"))
                {
                    op.operand = typeof(Entry).GetMethod("UseStockVideo", Any);
                    matches++;
                }
                video = Calls(op, typeof(MenuCamera), "get_video");
                yield return op;
            }
            if (matches != 1) throw new InvalidOperationException("Unexpected menu video branch");
        }

        static bool UseStockVideo(VideoPlayer player)
        {
            if (!player) { Drop(); return false; }
            if (!ReferenceEquals(player, owner)) return true;
            int w = Screen.width, h = Screen.height;
            if (h <= 0 || w * 18 <= h * 43)
            {
                if (width != 0)
                {
                    Drop();
                    SwitchClip(AdvancedGraphicsSettings.IsCurrentResolutionSupportedUltraWide() ?
                        wide : standard);
                }
                return true;
            }
            if (!player.isPlaying) { Drop(); return true; }
            if (width == 0)
            {
                width = -1; // Own playback while waiting for the first decoded frame.
                SwitchClip(standard);
                player.skipOnDrop = false;
                player.renderMode = VideoRenderMode.APIOnly;
            }
            var video = player.texture;
            if (!video) return false;
            if (width != w || height != h) Layout(w, h);
            if (!ReferenceEquals(front.texture, video))
            {
                front.texture = video;
                lastFrame = -1;
            }
            Filter(video, player.frame);
            return false;
        }
    }
}
