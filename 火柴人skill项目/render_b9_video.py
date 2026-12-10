#!/usr/bin/env python3
"""
B9 Whiteboard Animation Renderer (Native 9:16 · 1080x1920 · 30fps)
Topic: AI 辅助 Blender 3D 创作 4 种导演级玩法

Features:
- Pure white canvas (#FFFFFF), organic jittered black ink strokes (#1A1A1A),
  restrained red (#D93829), amber (#D97706), and slate gray (#565656) accents.
- Strict single-pen global serial stroke queue per scene (verified by b9_check_stroke_schedule.py).
- Genuine editor-like selection, continuous drag, alignment & release (Scene 2 & Scene 6).
- Exact voice-aligned single-line gray captions in portrait safe area (y=1600).
- Voice-first audio mix: continuous Edge-TTS narration + synchronized procedural SFX
  + original gentle minimalist marimba/piano bed (-25 dB).
"""
import argparse
import json
import math
import subprocess
import sys
import wave
from pathlib import Path
from typing import List, Tuple, Dict, Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
TOTAL_DURATION = 104.5

BASE_DIR = Path(__file__).resolve().parent
AUDIO_DIR = BASE_DIR / "audio"
OUT_DIR = BASE_DIR / "output"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Verified macOS Chinese fonts
FONT_BOLD = "/System/Library/Fonts/STHeiti Medium.ttc"
FONT_REG = "/System/Library/Fonts/Hiragino Sans GB.ttc"

INK = (26, 26, 26)
RED = (217, 56, 41)
AMBER = (224, 122, 34)
BLUE = (37, 99, 235)
GREEN = (22, 163, 74)
GRAY = (110, 114, 122)
LIGHT_GRAY = (215, 218, 224)
CAPTION_GRAY = (86, 86, 86)
WHITE = (255, 255, 255)


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(FONT_REG, size)


# ---------------------------------------------------------------------------
# Voice-aligned single-line semantic captions (from narration_timings.json)
# ---------------------------------------------------------------------------
CAPTIONS: List[Tuple[float, float, str]] = [
    (0.10, 4.35, "学 Blender 还在死磕布线、拓扑、手工雕模型？"),
    (4.80, 6.00, "其实换个思路"),
    (6.18, 8.40, "让 AI 干脏活累活"),
    (8.65, 10.25, "你只管当 3D 导演"),
    (10.65, 14.15, "第一种，最常用的 AI 资产摆盘"),
    (14.55, 17.20, "先用 AI 画一张白底参考图"),
    (17.35, 20.35, "丢进混元 3D、Tripo 或 Meshy"),
    (20.55, 22.85, "直接出带贴图的 GLB 模型"),
    (23.25, 26.35, "导入 Blender 摆好位置、打上灯光"),
    (26.45, 31.20, "出图出片，甚至导出 STL 做 3D 打印"),
    (31.60, 33.45, "第二种，动口不动手"),
    (33.85, 36.45, "Blender 底层全支持 Python"),
    (36.88, 39.75, "轻量玩法是让 AI 写一段脚本"),
    (39.85, 42.35, "切到 Scripting 页面粘贴运行"),
    (42.45, 44.80, "建筑群、展台瞬间生成"),
    (44.95, 47.15, "进阶直接接 Blender MCP"),
    (47.30, 50.00, "边聊天边实时改光影、调机位"),
    (50.38, 53.05, "第三种，分镜与概念图神器"),
    (53.45, 57.95, "不用做细，用简单方块圆柱搭白模"),
    (57.96, 60.80, "定出透视、焦段和光影方向"),
    (60.98, 64.65, "导出白模或深度图，再丢给 AI 重绘"),
    (65.05, 68.55, "多机位透视稳得一批，直接变大片"),
    (68.95, 71.10, "第四种，快速拍短片"),
    (71.52, 73.85, "跳过痛苦的手工绑骨和 K 帧"),
    (74.08, 78.85, "把 AI 的 T-Pose 角色传到 Mixamo 或 AccuRIG"),
    (78.96, 82.12, "一键自动绑骨，套上走路挥剑动作"),
    (82.22, 84.65, "导出 FBX 放回 Blender"),
    (84.75, 87.10, "架好相机就能渲染动画短片"),
    (87.52, 90.85, "最后记住这套极简导演快捷键"),
    (91.00, 94.00, "G 移动、R 旋转、S 缩放"),
    (94.15, 97.50, "小键盘 0 切相机，F12 渲染出图"),
    (97.90, 100.38, "把 Blender 当成你的 3D 摄影棚"),
    (100.50, 103.80, "点赞收藏，下次直接上手试！"),
]

# Scene boundaries [start, end)
SCENES = [
    (1, 0.00, 10.50),
    (2, 10.50, 31.45),
    (3, 31.45, 50.25),
    (4, 50.25, 68.80),
    (5, 68.80, 87.35),
    (6, 87.35, 104.50),
]


# ---------------------------------------------------------------------------
# Organic hand-drawn path builders
# ---------------------------------------------------------------------------
def jitter_pts(pts: List[Tuple[float, float]], amp: float = 1.6, seed: int = 1) -> List[Tuple[float, float]]:
    if len(pts) < 2:
        return pts
    rng = np.random.default_rng(seed)
    out = []
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / 14))
        for s in range(steps):
            u = s / steps
            jx = float(rng.normal(0, amp)) * math.sin(math.pi * u)
            jy = float(rng.normal(0, amp)) * math.sin(math.pi * u)
            out.append((x0 + (x1 - x0) * u + jx, y0 + (y1 - y0) * u + jy))
    out.append(pts[-1])
    return out


def line_pts(x0, y0, x1, y1, amp=1.4, seed=1):
    return jitter_pts([(x0, y0), (x1, y1)], amp=amp, seed=seed)


def circle_pts(cx, cy, r, start_deg=0, end_deg=360, n=36, amp=1.3, seed=1):
    rng = np.random.default_rng(seed)
    pts = []
    for i in range(n + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * (i / n))
        rr = r + float(rng.normal(0, amp * 0.7))
        pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
    return pts


def ellipse_pts(cx, cy, rx, ry, start_deg=0, end_deg=360, n=36, amp=1.2, seed=1):
    rng = np.random.default_rng(seed)
    pts = []
    for i in range(n + 1):
        a = math.radians(start_deg + (end_deg - start_deg) * (i / n))
        pts.append((cx + rx * math.cos(a) + float(rng.normal(0, amp * 0.5)),
                    cy + ry * math.sin(a) + float(rng.normal(0, amp * 0.5))))
    return pts


def rect_pts(x, y, w, h, amp=1.5, seed=1):
    return jitter_pts([(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)], amp=amp, seed=seed)


def arrow_head_pts(x1, y1, x2, y2, size=20, angle_deg=28, seed=1):
    ang = math.atan2(y2 - y1, x2 - x1)
    a1 = ang + math.pi - math.radians(angle_deg)
    a2 = ang + math.pi + math.radians(angle_deg)
    p1 = (x2 + size * math.cos(a1), y2 + size * math.sin(a1))
    p2 = (x2 + size * math.cos(a2), y2 + size * math.sin(a2))
    return jitter_pts([p1, (x2, y2), p2], amp=0.9, seed=seed)


def ease_pen(u: float) -> float:
    # Organic pen speed: gentle start, steady middle, slight settle at end
    u = max(0.0, min(1.0, u))
    return u * u * (3 - 2 * u)


def draw_partial_polyline(draw: ImageDraw.ImageDraw, pts: List[Tuple[float, float]], frac: float,
                          color: Tuple[int, int, int], width: int, dx: float = 0.0, dy: float = 0.0):
    if frac <= 0.0 or len(pts) < 2:
        return None
    shifted = [(x + dx, y + dy) for (x, y) in pts]
    if frac >= 1.0:
        draw.line(shifted, fill=color, width=width, joint="curve")
        return shifted[-1]

    # Cumulative arc length
    dists = [0.0]
    for i in range(len(shifted) - 1):
        dists.append(dists[-1] + math.hypot(shifted[i + 1][0] - shifted[i][0], shifted[i + 1][1] - shifted[i][1]))
    total = dists[-1]
    if total <= 1e-6:
        return shifted[0]
    target = total * ease_pen(frac)
    out = [shifted[0]]
    tip = shifted[0]
    for i in range(1, len(shifted)):
        if dists[i] <= target:
            out.append(shifted[i])
            tip = shifted[i]
        else:
            seg = dists[i] - dists[i - 1]
            r = (target - dists[i - 1]) / seg if seg > 1e-6 else 0.0
            tip = (
                shifted[i - 1][0] + (shifted[i][0] - shifted[i - 1][0]) * r,
                shifted[i - 1][1] + (shifted[i][1] - shifted[i - 1][1]) * r,
            )
            out.append(tip)
            break
    if len(out) >= 2:
        draw.line(out, fill=color, width=width, joint="curve")
    return tip


# ---------------------------------------------------------------------------
# Strict Single-Pen Scene Builder
# ---------------------------------------------------------------------------
class SceneScript:
    def __init__(self, scene_id: int, t_start: float, t_end: float):
        self.scene_id = scene_id
        self.t_start = t_start
        self.t_end = t_end
        self.cursor = t_start + 0.06  # global single-pen clock (strictly monotonic!)
        self.strokes: List[Dict[str, Any]] = []
        self.labels: List[Dict[str, Any]] = []
        self.drags: List[Dict[str, Any]] = []
        self.specials: List[Dict[str, Any]] = []
        self.sfx: List[Tuple[float, str, float]] = []  # (time_s, kind, gain)
        self._seed = scene_id * 1000

    def next_seed(self) -> int:
        self._seed += 1
        return self._seed

    def wait_until(self, t: float):
        if t > self.cursor:
            self.cursor = t

    def pause(self, dt: float):
        self.cursor += dt

    def add_stroke(self, gid: str, pts: List[Tuple[float, float]], dur: float,
                   color=INK, width=6, lift: float = 0.04, group: str = None, vanish_at: float = None):
        st = round(self.cursor, 4)
        en = round(self.cursor + max(0.06, dur), 4)
        self.strokes.append({
            "scene": self.scene_id,
            "gid": gid,
            "group": group or gid,
            "start": st,
            "end": en,
            "pts": pts,
            "color": color,
            "width": width,
            "vanish_at": vanish_at,
        })
        self.cursor = en + lift
        return st, en

    def add_label(self, gid: str, text: str, x: float, y: float, size: int = 44,
                  color=INK, bold: bool = True, align: str = "center",
                  t_on: float = None, reveal_dur: float = 0.25, group: str = None, vanish_at: float = None):
        if t_on is None:
            t_on = self.cursor
        self.labels.append({
            "gid": gid,
            "group": group or gid,
            "text": text,
            "x": x,
            "y": y,
            "size": size,
            "color": color,
            "bold": bold,
            "align": align,
            "t_on": round(t_on, 4),
            "reveal_dur": reveal_dur,
            "vanish_at": vanish_at,
        })

    def add_drag(self, group: str, t_select: float, t_move_start: float, t_move_end: float,
                 t_release: float, dx: float, dy: float, bbox: Tuple[int, int, int, int]):
        # Pause single-pen writing across the entire drag operation
        self.wait_until(t_select)
        self.drags.append({
            "group": group,
            "t_select": t_select,
            "t_move_start": t_move_start,
            "t_move_end": t_move_end,
            "t_release": t_release,
            "dx": dx,
            "dy": dy,
            "bbox": bbox,
        })
        self.wait_until(t_release + 0.08)

    def add_sfx(self, t: float, kind: str, gain: float = 0.35):
        self.sfx.append((round(t, 4), kind, gain))


def add_stickman(sc: SceneScript, gid: str, cx: float, cy: float, scale: float = 1.0,
                 pose: str = "neutral", dur_scale: float = 1.0, group: str = None, vanish_at: float = None):
    """Draw expressive round-headed stickman with single-pen serial strokes."""
    r = 38 * scale
    g = group or gid
    # Head
    sc.add_stroke(gid, circle_pts(cx, cy, r, -80, 290, n=32, amp=1.4, seed=sc.next_seed()),
                  0.24 * dur_scale, INK, int(6 * scale), 0.03, g, vanish_at)
    # Eyes + mouth
    if pose == "stressed":
        sc.add_stroke(gid, line_pts(cx - 16 * scale, cy - 10 * scale, cx - 6 * scale, cy - 2 * scale, 0.5, sc.next_seed()),
                      0.07 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, line_pts(cx + 16 * scale, cy - 10 * scale, cx + 6 * scale, cy - 2 * scale, 0.5, sc.next_seed()),
                      0.07 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, jitter_pts([(cx - 14 * scale, cy + 16 * scale), (cx - 5 * scale, cy + 10 * scale),
                                       (cx + 5 * scale, cy + 16 * scale), (cx + 14 * scale, cy + 10 * scale)], 0.6, sc.next_seed()),
                      0.09 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)
    elif pose == "happy" or pose == "director":
        sc.add_stroke(gid, circle_pts(cx - 12 * scale, cy - 6 * scale, 3 * scale, 0, 360, 10, 0.3, sc.next_seed()),
                      0.06 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, circle_pts(cx + 12 * scale, cy - 6 * scale, 3 * scale, 0, 360, 10, 0.3, sc.next_seed()),
                      0.06 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, circle_pts(cx, cy + 4 * scale, 15 * scale, 20, 160, 14, 0.5, sc.next_seed()),
                      0.09 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)
    else:
        sc.add_stroke(gid, circle_pts(cx - 11 * scale, cy - 5 * scale, 3 * scale, 0, 360, 10, 0.3, sc.next_seed()),
                      0.06 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, circle_pts(cx + 11 * scale, cy - 5 * scale, 3 * scale, 0, 360, 10, 0.3, sc.next_seed()),
                      0.06 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, line_pts(cx - 10 * scale, cy + 13 * scale, cx + 10 * scale, cy + 13 * scale, 0.5, sc.next_seed()),
                      0.07 * dur_scale, INK, int(4 * scale), 0.02, g, vanish_at)

    # Director cap
    if pose == "director":
        sc.add_stroke(gid, circle_pts(cx, cy - 10 * scale, 36 * scale, 195, 345, 16, 0.8, sc.next_seed()),
                      0.14 * dur_scale, RED, int(6 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, line_pts(cx - 32 * scale, cy - 22 * scale, cx + 52 * scale, cy - 22 * scale, 0.8, sc.next_seed()),
                      0.10 * dur_scale, RED, int(6 * scale), 0.03, g, vanish_at)

    # Torso
    neck_y = cy + r
    hip_y = neck_y + 115 * scale
    sc.add_stroke(gid, line_pts(cx, neck_y, cx, hip_y, 1.3, sc.next_seed()),
                  0.16 * dur_scale, INK, int(6 * scale), 0.03, g, vanish_at)

    # Arms
    sh_y = neck_y + 24 * scale
    if pose == "stressed":
        sc.add_stroke(gid, jitter_pts([(cx, sh_y), (cx - 58 * scale, cy + 16 * scale), (cx - 36 * scale, cy - 12 * scale)], 1.0, sc.next_seed()),
                      0.14 * dur_scale, INK, int(5 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, jitter_pts([(cx, sh_y), (cx + 58 * scale, cy + 16 * scale), (cx + 36 * scale, cy - 12 * scale)], 1.0, sc.next_seed()),
                      0.14 * dur_scale, INK, int(5 * scale), 0.02, g, vanish_at)
    elif pose == "tpose":
        sc.add_stroke(gid, line_pts(cx - 88 * scale, sh_y, cx + 88 * scale, sh_y, 1.0, sc.next_seed()),
                      0.16 * dur_scale, INK, int(5 * scale), 0.03, g, vanish_at)
    elif pose == "point_right":
        sc.add_stroke(gid, jitter_pts([(cx, sh_y), (cx - 42 * scale, sh_y + 44 * scale)], 1.0, sc.next_seed()),
                      0.11 * dur_scale, INK, int(5 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, jitter_pts([(cx, sh_y), (cx + 85 * scale, sh_y - 16 * scale)], 1.0, sc.next_seed()),
                      0.13 * dur_scale, INK, int(5 * scale), 0.02, g, vanish_at)
    elif pose == "sword":
        sc.add_stroke(gid, jitter_pts([(cx, sh_y), (cx - 48 * scale, sh_y + 32 * scale)], 1.0, sc.next_seed()),
                      0.11 * dur_scale, INK, int(5 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, jitter_pts([(cx, sh_y), (cx + 54 * scale, sh_y - 26 * scale), (cx + 76 * scale, sh_y - 52 * scale)], 1.0, sc.next_seed()),
                      0.14 * dur_scale, INK, int(5 * scale), 0.02, g, vanish_at)
        # Sword blade
        sc.add_stroke(gid, line_pts(cx + 76 * scale, sh_y - 52 * scale, cx + 148 * scale, sh_y - 110 * scale, 1.0, sc.next_seed()),
                      0.13 * dur_scale, RED, int(6 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, line_pts(cx + 66 * scale, sh_y - 62 * scale, cx + 88 * scale, sh_y - 40 * scale, 0.6, sc.next_seed()),
                      0.07 * dur_scale, RED, int(5 * scale), 0.02, g, vanish_at)
    else:
        sc.add_stroke(gid, jitter_pts([(cx, sh_y), (cx - 48 * scale, sh_y + 45 * scale)], 1.0, sc.next_seed()),
                      0.12 * dur_scale, INK, int(5 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, jitter_pts([(cx, sh_y), (cx + 54 * scale, sh_y + 24 * scale)], 1.0, sc.next_seed()),
                      0.12 * dur_scale, INK, int(5 * scale), 0.02, g, vanish_at)

    # Legs
    if pose == "sword":
        sc.add_stroke(gid, jitter_pts([(cx, hip_y), (cx - 46 * scale, hip_y + 62 * scale), (cx - 64 * scale, hip_y + 105 * scale)], 1.0, sc.next_seed()),
                      0.14 * dur_scale, INK, int(6 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, jitter_pts([(cx, hip_y), (cx + 52 * scale, hip_y + 52 * scale), (cx + 38 * scale, hip_y + 106 * scale)], 1.0, sc.next_seed()),
                      0.14 * dur_scale, INK, int(6 * scale), 0.03, g, vanish_at)
    else:
        sc.add_stroke(gid, line_pts(cx, hip_y, cx - 34 * scale, hip_y + 102 * scale, 1.1, sc.next_seed()),
                      0.13 * dur_scale, INK, int(6 * scale), 0.02, g, vanish_at)
        sc.add_stroke(gid, line_pts(cx, hip_y, cx + 34 * scale, hip_y + 102 * scale, 1.1, sc.next_seed()),
                      0.13 * dur_scale, INK, int(6 * scale), 0.03, g, vanish_at)


# ---------------------------------------------------------------------------
# Build All 6 Scenes (strictly aligned to actual voice boundaries)
# ---------------------------------------------------------------------------
def build_all_scenes() -> List[SceneScript]:
    scenes = []

    # =========================================================================
    # SCENE 1 (0.00 - 10.50s): Hook — Stop sculpting by hand, be the 3D Director
    # =========================================================================
    s1 = SceneScript(1, 0.00, 10.50)
    # Top heading
    s1.add_label("s1_tag", "AI × BLENDER · 知识科普", W / 2, 165, 34, GRAY, bold=False, t_on=0.15)
    # Messy wireframe cube (manual topology headache)
    s1.add_stroke("s1_mesh", rect_pts(150, 310, 260, 220, 2.0, s1.next_seed()), 0.35, GRAY, 5, 0.04)
    s1.add_stroke("s1_mesh", rect_pts(205, 260, 260, 220, 2.0, s1.next_seed()), 0.32, GRAY, 4, 0.03)
    for (x0, y0, x1, y1) in [(150, 310, 205, 260), (410, 310, 465, 260), (410, 530, 465, 480),
                             (235, 310, 235, 530), (325, 310, 325, 530), (150, 385, 410, 385), (150, 460, 410, 460)]:
        s1.add_stroke("s1_mesh", line_pts(x0, y0, x1, y1, 1.2, s1.next_seed()), 0.11, GRAY, 3, 0.02)
    s1.add_label("s1_mesh_lbl", "手工布线 / 拓扑", 285, 575, 34, GRAY, bold=False, t_on=1.95)

    # Stressed stickman on right
    add_stickman(s1, "s1_stressed", 750, 345, scale=1.05, pose="stressed", dur_scale=0.85)
    # Sweat / stress lines
    s1.add_stroke("s1_stress", line_pts(670, 280, 645, 255, 0.6, s1.next_seed()), 0.08, RED, 5, 0.02)
    s1.add_stroke("s1_stress", line_pts(830, 280, 855, 255, 0.6, s1.next_seed()), 0.08, RED, 5, 0.02)

    # Cross out manual sculpting right as narrator says "其实换个思路" (4.80s)
    s1.wait_until(4.65)
    s1.add_sfx(4.70, "slash", 0.35)
    s1.add_stroke("s1_cross", line_pts(130, 245, 485, 560, 2.0, s1.next_seed()), 0.24, RED, 10, 0.04)
    s1.add_stroke("s1_cross", line_pts(485, 245, 130, 560, 2.0, s1.next_seed()), 0.24, RED, 10, 0.05)

    # Divider line & Director reveal (6.1s - 10.2s)
    s1.wait_until(5.75)
    s1.add_stroke("s1_div", line_pts(120, 710, 960, 710, 1.5, s1.next_seed()), 0.28, LIGHT_GRAY, 4, 0.04)

    # Director stickman with cap + clapperboard
    add_stickman(s1, "s1_director", 290, 900, scale=1.15, pose="director", dur_scale=0.85)
    # Clapperboard
    s1.add_sfx(8.65, "clap", 0.45)
    s1.add_stroke("s1_clap", rect_pts(390, 920, 128, 96, 1.4, s1.next_seed()), 0.24, INK, 6, 0.03)
    s1.add_stroke("s1_clap", line_pts(390, 950, 518, 950, 1.0, s1.next_seed()), 0.12, INK, 5, 0.02)
    s1.add_stroke("s1_clap", line_pts(390, 920, 514, 886, 1.2, s1.next_seed()), 0.15, RED, 7, 0.03)

    # Core big thesis text on right/bottom
    s1.add_label("s1_t1", "AI 干脏活累活", 755, 895, 50, INK, bold=True, t_on=6.70)
    s1.add_label("s1_t2", "你只管当 3D 导演", 755, 985, 52, RED, bold=True, t_on=8.70)
    s1.add_stroke("s1_underline", line_pts(565, 1030, 945, 1030, 1.8, s1.next_seed()), 0.30, RED, 7, 0.04)
    s1.add_label("s1_sub", "3D 组装台  +  摄影棚  +  脚本画布", W / 2, 1280, 40, GRAY, bold=False, t_on=9.30)
    scenes.append(s1)

    # =========================================================================
    # SCENE 2 (10.50 - 31.45s): Play 1 — AI 3D Assets -> Drag into Blender Studio
    # Includes genuine B9 editor drag at 23.2s - 24.8s!
    # =========================================================================
    s2 = SceneScript(2, 10.50, 31.45)
    # Header badge
    s2.add_stroke("s2_hdr", rect_pts(110, 150, 120, 74, 1.2, s2.next_seed()), 0.24, RED, 6, 0.03)
    s2.add_label("s2_num", "01", 170, 187, 44, RED, bold=True, t_on=10.85)
    s2.add_label("s2_title", "AI 生成 3D 资产 → 摆盘打光", 565, 187, 46, INK, bold=True, t_on=11.10)
    s2.add_stroke("s2_hline", line_pts(110, 245, 970, 245, 1.4, s2.next_seed()), 0.25, LIGHT_GRAY, 4, 0.05)

    # Step 1: White-background reference image card (14.5s)
    s2.wait_until(14.30)
    s2.add_sfx(14.55, "tap", 0.30)
    s2.add_stroke("s2_ref", rect_pts(130, 310, 300, 220, 1.4, s2.next_seed()), 0.35, INK, 6, 0.04)
    # Little robot/figurine sketch inside card
    s2.add_stroke("s2_ref_fig", circle_pts(280, 380, 32, 0, 360, 24, 1.0, s2.next_seed()), 0.20, INK, 5, 0.03)
    s2.add_stroke("s2_ref_fig", rect_pts(246, 416, 68, 72, 1.0, s2.next_seed()), 0.22, INK, 5, 0.03)
    s2.add_label("s2_ref_lbl", "1. 白底参考图", 280, 565, 36, INK, bold=True, t_on=15.35)

    # Arrow right -> AI 3D box (17.2s)
    s2.wait_until(17.10)
    s2.add_stroke("s2_arr1", line_pts(445, 420, 565, 420, 1.2, s2.next_seed()), 0.22, AMBER, 7, 0.02)
    s2.add_stroke("s2_arr1", arrow_head_pts(445, 420, 565, 420, 22, 28, s2.next_seed()), 0.14, AMBER, 7, 0.03)
    s2.add_sfx(17.75, "pop", 0.32)
    s2.add_stroke("s2_ai3d", rect_pts(585, 310, 365, 220, 1.5, s2.next_seed()), 0.36, AMBER, 6, 0.04)
    s2.add_label("s2_ai3d_t", "AI 图生 3D", 767, 365, 40, AMBER, bold=True, t_on=17.90)
    s2.add_label("s2_ai3d_sub", "混元 3D / Tripo / Meshy", 767, 440, 25, INK, bold=False, t_on=18.50)

    # Draggable .glb 3D model card starts at middle (20.4s)
    s2.wait_until(20.30)
    s2.add_sfx(20.60, "pop", 0.35)
    glb_g = "s2_glb_card"
    s2.add_stroke("s2_glb", rect_pts(605, 625, 325, 195, 1.4, s2.next_seed()), 0.34, BLUE, 6, 0.03, group=glb_g)
    # 3D wireframe cube icon inside glb card
    s2.add_stroke("s2_glb", rect_pts(632, 682, 62, 62, 1.0, s2.next_seed()), 0.20, BLUE, 5, 0.02, group=glb_g)
    s2.add_stroke("s2_glb", rect_pts(650, 664, 62, 62, 1.0, s2.next_seed()), 0.20, BLUE, 4, 0.02, group=glb_g)
    s2.add_stroke("s2_glb", line_pts(632, 682, 650, 664, 0.7, s2.next_seed()), 0.10, BLUE, 4, 0.02, group=glb_g)
    s2.add_stroke("s2_glb", line_pts(694, 682, 712, 664, 0.7, s2.next_seed()), 0.10, BLUE, 4, 0.02, group=glb_g)
    s2.add_label("s2_glb_t", "成品 .GLB", 825, 700, 34, BLUE, bold=True, t_on=21.55, group=glb_g)
    s2.add_label("s2_glb_s", "带贴图模型", 825, 750, 26, GRAY, bold=False, t_on=21.85, group=glb_g)

    # Draw Blender Studio stage at bottom BEFORE dragging .glb into it!
    s2.add_stroke("s2_stage", rect_pts(110, 930, 860, 520, 1.6, s2.next_seed()), 0.48, INK, 6, 0.04)
    s2.add_label("s2_stage_lbl", "Blender 3D 摄影棚", 285, 975, 34, GRAY, bold=True, t_on=22.45)

    # GENUINE B9 EDITOR DRAG: acquire .glb card -> drag smoothly into Blender stage -> release!
    # Source center ~(767, 722) -> target center ~(510, 1210), delta = (-257, +488)
    s2.add_sfx(23.15, "click", 0.35)
    s2.add_sfx(24.75, "drop", 0.35)
    s2.add_drag(
        group=glb_g,
        t_select=23.10,
        t_move_start=23.45,
        t_move_end=24.65,
        t_release=24.95,
        dx=-257,
        dy=488,
        bbox=(605, 625, 930, 820),
    )

    # Studio spotlight & rays turning on ("打上灯光", 25.4s)
    s2.wait_until(25.20)
    s2.add_sfx(25.60, "chime", 0.32)
    s2.add_stroke("s2_light", rect_pts(175, 1045, 74, 48, 1.0, s2.next_seed()), 0.20, AMBER, 6, 0.02)
    s2.add_stroke("s2_light", line_pts(249, 1068, 365, 1140, 1.0, s2.next_seed()), 0.16, AMBER, 4, 0.02)
    s2.add_stroke("s2_light", line_pts(249, 1085, 355, 1215, 1.0, s2.next_seed()), 0.16, AMBER, 4, 0.02)
    s2.add_stroke("s2_light", line_pts(238, 1093, 330, 1280, 1.0, s2.next_seed()), 0.16, AMBER, 4, 0.03)

    # Output badges on right ("出图、出片、STL 3D打印", 26.5s - 30.8s)
    s2.wait_until(26.40)
    s2.add_sfx(26.50, "tap", 0.28)
    s2.add_stroke("s2_out1", rect_pts(710, 1040, 225, 86, 1.2, s2.next_seed()), 0.24, GREEN, 5, 0.03)
    s2.add_label("s2_o1", "渲染出图 / 视频", 822, 1083, 28, GREEN, bold=True, t_on=26.75)

    s2.wait_until(28.20)
    s2.add_sfx(28.45, "tap", 0.30)
    s2.add_stroke("s2_out2", rect_pts(710, 1165, 225, 100, 1.2, s2.next_seed()), 0.26, RED, 5, 0.03)
    s2.add_label("s2_o2", "导出 .STL", 822, 1198, 30, RED, bold=True, t_on=28.60)
    s2.add_label("s2_o2b", "直接 3D 打印", 822, 1236, 26, GRAY, bold=False, t_on=29.20)
    scenes.append(s2)

    # =========================================================================
    # SCENE 3 (31.45 - 50.25s): Play 2 — Python Scripting & Blender MCP
    # =========================================================================
    s3 = SceneScript(3, 31.45, 50.25)
    s3.add_stroke("s3_hdr", rect_pts(110, 150, 120, 74, 1.2, s3.next_seed()), 0.24, RED, 6, 0.03)
    s3.add_label("s3_num", "02", 170, 187, 44, RED, bold=True, t_on=31.75)
    s3.add_label("s3_title", "AI 写脚本 / Blender MCP", 550, 187, 46, INK, bold=True, t_on=32.00)
    s3.add_stroke("s3_hline", line_pts(110, 245, 970, 245, 1.4, s3.next_seed()), 0.22, LIGHT_GRAY, 4, 0.05)

    # Top: Blender Python API badge + Stickman speaking
    s3.wait_until(33.75)
    add_stickman(s3, "s3_man", 230, 315, scale=0.72, pose="point_right", dur_scale=0.80)
    # Speech bubble
    s3.add_stroke("s3_bub", rect_pts(355, 295, 595, 130, 1.4, s3.next_seed()), 0.34, BLUE, 5, 0.03)
    s3.add_label("s3_bub_t", "“帮我用 bpy 生成一组几何展台”", 652, 360, 34, BLUE, bold=True, t_on=36.00)

    # Middle: Scripting code window + Run button (37.5s - 42.3s)
    s3.wait_until(37.40)
    s3.add_sfx(37.60, "tap", 0.28)
    s3.add_stroke("s3_code", rect_pts(120, 560, 840, 260, 1.4, s3.next_seed()), 0.40, INK, 5, 0.04)
    s3.add_label("s3_code_h", "Blender · Scripting 页面", 170, 602, 30, GRAY, bold=True, align="left", t_on=38.30)
    s3.add_label("s3_c1", "import bpy", 170, 665, 32, INK, bold=False, align="left", t_on=38.85)
    s3.add_label("s3_c2", "bpy.ops.mesh.primitive_cube_add()", 170, 715, 30, INK, bold=False, align="left", t_on=39.35)
    s3.add_label("s3_c3", "# 批量阵列 / 灯光 / 相机运镜", 170, 765, 28, GRAY, bold=False, align="left", t_on=40.10)

    # Green Run button (41.3s)
    s3.wait_until(41.20)
    s3.add_sfx(41.70, "click", 0.38)
    s3.add_stroke("s3_run", rect_pts(760, 582, 170, 66, 1.0, s3.next_seed()), 0.22, GREEN, 6, 0.02)
    s3.add_label("s3_run_t", "▶ 运行", 845, 615, 32, GREEN, bold=True, t_on=41.55)

    # Instant generated buildings/podiums pop up below (42.4s - 44.6s)
    s3.wait_until(42.35)
    s3.add_sfx(42.50, "pop", 0.32)
    s3.add_stroke("s3_bld", line_pts(130, 1140, 950, 1140, 1.4, s3.next_seed()), 0.24, INK, 6, 0.03)
    for idx, (bx, bw, bh) in enumerate([(170, 110, 150), (310, 130, 220), (470, 120, 185), (620, 140, 240), (790, 110, 140)]):
        s3.add_stroke("s3_bld", rect_pts(bx, 1140 - bh, bw, bh, 1.3, s3.next_seed()), 0.22, INK, 5, 0.03)
        if idx in (1, 3):
            s3.add_sfx(s3.cursor - 0.1, "tap", 0.22)
    s3.add_label("s3_bld_t", "建筑群 / 参数化展台 瞬间生成", W / 2, 1190, 34, GREEN, bold=True, t_on=43.90)

    # Bottom: Blender MCP real-time chat bar (44.95s - 49.8s)
    s3.wait_until(44.95)
    s3.add_sfx(45.30, "chime", 0.35)
    s3.add_stroke("s3_mcp", rect_pts(120, 1270, 840, 195, 1.5, s3.next_seed()), 0.38, RED, 6, 0.04)
    s3.add_label("s3_mcp_h", "进阶：Blender MCP 实时对话控制", W / 2, 1320, 38, RED, bold=True, t_on=45.75)
    s3.add_label("s3_mcp_b", "「换成暖色调光影」 · 「把机位拉低 15°」", W / 2, 1395, 34, INK, bold=False, t_on=47.55)
    scenes.append(s3)

    # =========================================================================
    # SCENE 4 (50.25 - 68.80s): Play 3 — Whitebox Blockout + AI Redraw
    # =========================================================================
    s4 = SceneScript(4, 50.25, 68.80)
    s4.add_stroke("s4_hdr", rect_pts(110, 150, 120, 74, 1.2, s4.next_seed()), 0.24, RED, 6, 0.03)
    s4.add_label("s4_num", "03", 170, 187, 44, RED, bold=True, t_on=50.55)
    s4.add_label("s4_title", "白模定透视 + AI 重绘", 540, 187, 46, INK, bold=True, t_on=50.85)
    s4.add_stroke("s4_hline", line_pts(110, 245, 970, 245, 1.4, s4.next_seed()), 0.22, LIGHT_GRAY, 4, 0.05)

    # Upper frame: Simple whitebox perspective street (53.4s - 60.5s)
    s4.wait_until(53.40)
    s4.add_stroke("s4_wb", rect_pts(130, 300, 820, 420, 1.5, s4.next_seed()), 0.38, GRAY, 5, 0.04)
    s4.add_label("s4_wb_tag", "Blender 极简白模（只定空间）", 345, 340, 30, GRAY, bold=True, t_on=54.30)
    # Perspective vanishing lines
    vp_x, vp_y = 540, 520
    s4.add_stroke("s4_persp", line_pts(130, 720, vp_x, vp_y, 1.0, s4.next_seed()), 0.24, LIGHT_GRAY, 3, 0.02)
    s4.add_stroke("s4_persp", line_pts(950, 720, vp_x, vp_y, 1.0, s4.next_seed()), 0.24, LIGHT_GRAY, 3, 0.02)
    # Simple block buildings + cylinder
    s4.add_stroke("s4_blk", rect_pts(185, 430, 155, 250, 1.3, s4.next_seed()), 0.30, INK, 6, 0.03)
    s4.add_stroke("s4_blk", rect_pts(740, 445, 150, 235, 1.3, s4.next_seed()), 0.30, INK, 6, 0.03)
    # Cylinder (center-left)
    s4.add_stroke("s4_cyl", ellipse_pts(435, 515, 42, 16, 0, 360, 24, 0.9, s4.next_seed()), 0.22, INK, 5, 0.02)
    s4.add_stroke("s4_cyl", line_pts(393, 515, 393, 665, 0.9, s4.next_seed()), 0.16, INK, 5, 0.02)
    s4.add_stroke("s4_cyl", line_pts(477, 515, 477, 665, 0.9, s4.next_seed()), 0.16, INK, 5, 0.02)
    s4.add_stroke("s4_cyl", ellipse_pts(435, 665, 42, 16, 0, 180, 16, 0.8, s4.next_seed()), 0.16, INK, 5, 0.03)
    # Sun light arrow
    s4.wait_until(59.60)
    s4.add_stroke("s4_sun", circle_pts(875, 365, 26, 0, 360, 20, 0.8, s4.next_seed()), 0.18, AMBER, 5, 0.02)
    s4.add_stroke("s4_sun", line_pts(845, 395, 765, 455, 0.9, s4.next_seed()), 0.18, AMBER, 5, 0.03)
    s4.add_label("s4_wb_lbl", "透视 · 焦段 · 光影方向", W / 2, 760, 32, INK, bold=True, t_on=58.30)

    # Middle arrow: Depth / ControlNet redraw (61.0s - 64.5s)
    s4.wait_until(60.95)
    s4.add_sfx(61.40, "whoosh", 0.35)
    s4.add_stroke("s4_arr", line_pts(270, 795, 270, 910, 1.2, s4.next_seed()), 0.24, RED, 8, 0.02)
    s4.add_stroke("s4_arr", arrow_head_pts(270, 795, 270, 910, 24, 28, s4.next_seed()), 0.16, RED, 8, 0.03)
    s4.add_label("s4_pipe", "白模 / Depth 深度图 → AI 重绘", 320, 855, 34, RED, bold=True, align="left", t_on=61.60)

    # Lower frame: Detailed cinematic concept frame matching exact same perspective (64.2s - 68.5s)
    s4.wait_until(63.80)
    s4.add_sfx(64.50, "shutter", 0.40)
    s4.add_stroke("s4_fin", rect_pts(130, 935, 820, 440, 1.5, s4.next_seed()), 0.38, INK, 7, 0.04)
    # Detailed architectural windows, eaves, glowing sun rays, dramatic horizon
    s4.add_stroke("s4_fin_b1", rect_pts(185, 1065, 155, 270, 1.2, s4.next_seed()), 0.28, INK, 6, 0.02)
    # Windows on left building
    for wy in (1100, 1160, 1220):
        s4.add_stroke("s4_fin_w", line_pts(210, wy, 315, wy, 0.8, s4.next_seed()), 0.10, AMBER, 5, 0.02)
    # Right building + roof overhang
    s4.add_stroke("s4_fin_b2", rect_pts(740, 1080, 150, 255, 1.2, s4.next_seed()), 0.28, INK, 6, 0.02)
    s4.add_stroke("s4_fin_b2", line_pts(720, 1080, 910, 1080, 1.2, s4.next_seed()), 0.14, RED, 7, 0.02)
    # Hero silhouette standing in center perspective
    add_stickman(s4, "s4_hero", 540, 1185, scale=0.62, pose="happy", dur_scale=0.65)
    s4.add_label("s4_fin_tag", "多机位透视 100% 稳定 · 写实概念大片", W / 2, 1425, 36, RED, bold=True, t_on=65.40)
    scenes.append(s4)

    # =========================================================================
    # SCENE 5 (68.80 - 87.35s): Play 4 — Auto-Rigging & Fast Animation
    # =========================================================================
    s5 = SceneScript(5, 68.80, 87.35)
    s5.add_stroke("s5_hdr", rect_pts(110, 150, 120, 74, 1.2, s5.next_seed()), 0.24, RED, 6, 0.03)
    s5.add_label("s5_num", "04", 170, 187, 44, RED, bold=True, t_on=69.10)
    s5.add_label("s5_title", "3D 资产 + 自动绑骨拍短片", 560, 187, 46, INK, bold=True, t_on=69.40)
    s5.add_stroke("s5_hline", line_pts(110, 245, 970, 245, 1.4, s5.next_seed()), 0.22, LIGHT_GRAY, 4, 0.05)

    # Top-left: T-Pose character (74.0s)
    s5.wait_until(73.80)
    add_stickman(s5, "s5_tpose", 280, 390, scale=1.0, pose="tpose", dur_scale=0.80)
    s5.add_label("s5_t_lbl", "T-Pose 角色模型", 280, 685, 34, INK, bold=True, t_on=75.30)

    # Arrow -> Mixamo / AccuRIG (76.3s)
    s5.wait_until(76.20)
    s5.add_stroke("s5_arr1", line_pts(415, 495, 535, 495, 1.1, s5.next_seed()), 0.22, BLUE, 7, 0.02)
    s5.add_stroke("s5_arr1", arrow_head_pts(415, 495, 535, 495, 22, 28, s5.next_seed()), 0.14, BLUE, 7, 0.03)
    s5.add_sfx(76.80, "pop", 0.32)
    s5.add_stroke("s5_rigbox", rect_pts(555, 355, 395, 280, 1.4, s5.next_seed()), 0.36, BLUE, 6, 0.04)
    s5.add_label("s5_rig_t", "Mixamo / AccuRIG", 752, 415, 38, BLUE, bold=True, t_on=76.95)
    s5.add_label("s5_rig_s1", "1. 一键自动绑骨", 752, 490, 34, GREEN, bold=True, t_on=79.10)
    s5.add_label("s5_rig_s2", "2. 套用走路 / 挥剑动作", 752, 555, 31, INK, bold=False, t_on=80.35)

    # Red bone joints light up on T-Pose! (79.0s)
    s5.wait_until(78.95)
    s5.add_sfx(79.15, "chime", 0.32)
    for (jx, jy) in [(280, 452), (225, 452), (335, 452), (280, 543), (255, 610), (305, 610)]:
        s5.add_stroke("s5_joints", circle_pts(jx, jy, 10, 0, 360, 14, 0.4, s5.next_seed()), 0.11, RED, 5, 0.02)

    # Bottom: Dynamic Sword Action inside Blender Camera REC viewfinder (82.2s - 87.0s)
    s5.wait_until(82.10)
    s5.add_stroke("s5_arr2", line_pts(540, 720, 540, 825, 1.1, s5.next_seed()), 0.22, RED, 7, 0.02)
    s5.add_stroke("s5_arr2", arrow_head_pts(540, 720, 540, 825, 22, 28, s5.next_seed()), 0.14, RED, 7, 0.03)
    s5.add_label("s5_fbx", "导出 .FBX 放回 Blender", 740, 775, 32, RED, bold=True, t_on=82.50)

    # Camera viewfinder frame
    s5.add_stroke("s5_cam", rect_pts(130, 855, 820, 525, 1.5, s5.next_seed()), 0.40, INK, 6, 0.04)
    # REC dot + label
    s5.add_stroke("s5_rec", circle_pts(185, 910, 13, 0, 360, 16, 0.4, s5.next_seed()), 0.14, RED, 8, 0.02)
    s5.add_label("s5_rec_t", "REC · 相机渲染短片", 218, 910, 32, RED, bold=True, align="left", t_on=84.80)

    # Dynamic sword-swinging stickman!
    s5.add_sfx(81.40, "whoosh", 0.35)
    add_stickman(s5, "s5_action", 495, 1045, scale=1.08, pose="sword", dur_scale=0.80)
    # Motion arc lines around sword
    s5.add_stroke("s5_arc", circle_pts(570, 1020, 130, -85, -15, 16, 1.0, s5.next_seed()), 0.18, AMBER, 5, 0.03)
    scenes.append(s5)

    # =========================================================================
    # SCENE 6 (87.35 - 104.50s): Minimalist Director Shortcuts + Clean White Ending
    # Includes second subtle B9 editor drag aligning the final badge!
    # =========================================================================
    s6 = SceneScript(6, 87.35, 104.50)
    s6.add_label("s6_title", "极简「导演」快捷键清单", W / 2, 185, 52, INK, bold=True, t_on=87.60)
    s6.add_stroke("s6_ul", line_pts(220, 232, 860, 232, 1.6, s6.next_seed()), 0.30, RED, 6, 0.05)

    # 5 keycap cards timed to exact speech!
    # G (91.00), R (91.92), S (93.12), 0 (94.16), F12 (95.96)
    keys = [
        (90.70, "G", "移动物体", 130, 320, 250, 195, BLUE),
        (91.75, "R", "旋转角度", 415, 320, 250, 195, AMBER),
        (92.95, "S", "缩放大小", 700, 320, 250, 195, GREEN),
        (94.10, "小键盘 0", "切换相机视角", 160, 575, 355, 195, RED),
        (95.85, "F12", "一键渲染出图", 565, 575, 355, 195, INK),
    ]
    for (kt, kname, kdesc, kx, ky, kw, kh, kcol) in keys:
        s6.wait_until(kt)
        s6.add_sfx(kt + 0.15, "tap", 0.34)
        s6.add_stroke(f"s6_k_{kname}", rect_pts(kx, ky, kw, kh, 1.3, s6.next_seed()), 0.28, kcol, 6, 0.03)
        s6.add_label(f"s6_kn_{kname}", kname, kx + kw / 2, ky + 72, 52 if len(kname) <= 3 else 40, kcol, bold=True, t_on=kt + 0.12)
        s6.add_label(f"s6_kd_{kname}", kdesc, kx + kw / 2, ky + 142, 32, GRAY, bold=False, t_on=kt + 0.25)

    # Final takeaway badge drawn slightly off-center, then dragged into clean center alignment!
    s6.wait_until(97.10)
    badge_g = "s6_badge"
    s6.add_stroke("s6_b", rect_pts(220, 880, 640, 150, 1.5, s6.next_seed()), 0.36, RED, 7, 0.04, group=badge_g)
    s6.add_label("s6_bt", "把 Blender 当成你的 3D 摄影棚", 540, 955, 40, RED, bold=True, t_on=97.60, group=badge_g)

    # Smooth editor drag down into final resting spot (98.0s - 99.3s)
    s6.add_sfx(98.05, "click", 0.30)
    s6.add_sfx(99.20, "drop", 0.32)
    s6.add_drag(
        group=badge_g,
        t_select=98.00,
        t_move_start=98.25,
        t_move_end=99.15,
        t_release=99.40,
        dx=0,
        dy=130,
        bbox=(220, 880, 860, 1030),
    )

    # Smiling director stickman + CTA on clean white canvas (99.6s - 104.5s)
    add_stickman(s6, "s6_end_man", 540, 1235, scale=0.88, pose="director", dur_scale=0.75)
    s6.add_sfx(100.55, "chime", 0.35)
    s6.add_label("s6_cta", "点赞 · 收藏 · 下次直接上手试！", W / 2, 1485, 36, INK, bold=True, t_on=100.60)
    scenes.append(s6)

    return scenes


# ---------------------------------------------------------------------------
# Procedural Clean SFX & Gentle Minimalist Bed Synthesizer
# ---------------------------------------------------------------------------
def synth_audio_mix(scenes: List[SceneScript], duration_s: float, out_wav: Path):
    sr = 44100
    n_samples = int(duration_s * sr)
    mix = np.zeros(n_samples, dtype=np.float32)

    # 1. Original gentle minimalist warm marimba/piano bed (-25 dB, clean resolve)
    notes_hz = [261.63, 329.63, 392.00, 523.25, 440.00, 392.00, 329.63, 293.66]
    step_s = 0.75
    t_note = 0.25
    idx = 0
    while t_note < duration_s - 1.2:
        freq = notes_hz[idx % len(notes_hz)]
        dur = 0.65
        s0 = int(t_note * sr)
        length = min(int(dur * sr), n_samples - s0)
        if length > 0:
            tt = np.arange(length, dtype=np.float32) / sr
            env = np.exp(-tt * 5.2) * np.minimum(1.0, tt / 0.015)
            tone = (0.75 * np.sin(2 * np.pi * freq * tt) + 0.25 * np.sin(2 * np.pi * freq * 2 * tt)) * env
            # Gentle fade out in final 3 seconds
            fade = 1.0 if t_note < duration_s - 3.5 else max(0.0, (duration_s - 0.8 - t_note) / 2.7)
            mix[s0:s0 + length] += 0.032 * fade * tone
        t_note += step_s
        idx += 1

    # 2. Action-synchronized restrained SFX
    rng = np.random.default_rng(42)
    for sc in scenes:
        for (ts, kind, gain) in sc.sfx:
            if ts >= duration_s:
                continue
            s0 = int(ts * sr)
            if kind == "tap":
                length = int(0.07 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                sig = np.sin(2 * np.pi * 680 * tt) * np.exp(-tt * 65)
            elif kind == "pop":
                length = int(0.11 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                f = 320 + 520 * (tt / 0.11)
                sig = np.sin(2 * np.pi * f * tt) * np.exp(-tt * 34)
            elif kind == "click":
                length = int(0.04 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                sig = (rng.normal(0, 0.5, length) + np.sin(2 * np.pi * 1600 * tt)) * np.exp(-tt * 140)
            elif kind == "drop":
                length = int(0.09 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                sig = np.sin(2 * np.pi * 240 * tt) * np.exp(-tt * 42)
            elif kind == "clap":
                length = int(0.12 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                sig = rng.normal(0, 1.0, length).astype(np.float32) * np.exp(-tt * 55)
            elif kind == "slash":
                length = int(0.18 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                sig = rng.normal(0, 0.7, length).astype(np.float32) * np.sin(np.pi * tt / 0.18) * np.exp(-tt * 12)
            elif kind == "whoosh":
                length = int(0.28 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                noise = rng.normal(0, 0.5, length).astype(np.float32)
                # simple moving average smooth
                kernel = np.ones(18, dtype=np.float32) / 18.0
                sig = np.convolve(noise, kernel, mode="same") * np.sin(np.pi * tt / 0.28)
            elif kind == "shutter":
                length = int(0.08 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                sig = rng.normal(0, 0.9, length).astype(np.float32) * np.exp(-tt * 70)
            elif kind == "chime":
                length = int(0.35 * sr)
                tt = np.arange(length, dtype=np.float32) / sr
                sig = (0.6 * np.sin(2 * np.pi * 880 * tt) + 0.4 * np.sin(2 * np.pi * 1318.5 * tt)) * np.exp(-tt * 11)
            else:
                continue
            end = min(n_samples, s0 + len(sig))
            if end > s0:
                mix[s0:end] += gain * 0.45 * sig[:end - s0]

    mix = np.clip(mix, -0.95, 0.95)
    pcm = (mix * 32767).astype(np.int16)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ---------------------------------------------------------------------------
# Frame Renderer
# ---------------------------------------------------------------------------
def get_group_offset(sc: SceneScript, group: str, t: float) -> Tuple[float, float, dict]:
    dx, dy = 0.0, 0.0
    active_ui = None
    for d in sc.drags:
        if d["group"] != group:
            continue
        if t < d["t_select"]:
            continue
        elif t < d["t_move_start"]:
            active_ui = {"bbox": d["bbox"], "dx": dx, "dy": dy, "dragging": False}
        elif t < d["t_move_end"]:
            u = ease_pen((t - d["t_move_start"]) / max(1e-4, d["t_move_end"] - d["t_move_start"]))
            dx += d["dx"] * u
            dy += d["dy"] * u
            active_ui = {"bbox": d["bbox"], "dx": dx, "dy": dy, "dragging": True}
        elif t < d["t_release"]:
            dx += d["dx"]
            dy += d["dy"]
            active_ui = {"bbox": d["bbox"], "dx": dx, "dy": dy, "dragging": False}
        else:
            dx += d["dx"]
            dy += d["dy"]
    return dx, dy, active_ui


def draw_editor_ui(draw: ImageDraw.ImageDraw, ui: dict):
    x0, y0, x1, y1 = ui["bbox"]
    dx, dy = ui["dx"], ui["dy"]
    x0, y0, x1, y1 = x0 + dx - 14, y0 + dy - 14, x1 + dx + 14, y1 + dy + 14
    # Dashed selection rectangle
    dash = 14
    for x in range(int(x0), int(x1), dash * 2):
        draw.line([(x, y0), (min(x + dash, x1), y0)], fill=BLUE, width=3)
        draw.line([(x, y1), (min(x + dash, x1), y1)], fill=BLUE, width=3)
    for y in range(int(y0), int(y1), dash * 2):
        draw.line([(x0, y), (x0, min(y + dash, y1))], fill=BLUE, width=3)
        draw.line([(x1, y), (x1, min(y + dash, y1))], fill=BLUE, width=3)
    # Corner handles
    for hx, hy in [(x0, y0), (x1, y0), (x0, y1), (x1, y1)]:
        draw.rectangle([hx - 7, hy - 7, hx + 7, hy + 7], fill=WHITE, outline=BLUE, width=3)
    # Crisp mouse cursor attached to lower-right corner
    cx, cy = x1 - 24, y1 - 18
    cursor_poly = [(cx, cy), (cx, cy + 36), (cx + 10, cy + 27), (cx + 18, cy + 40),
                   (cx + 24, cy + 36), (cx + 16, cy + 23), (cx + 28, cy + 23)]
    draw.polygon(cursor_poly, fill=INK, outline=WHITE)


def render_frame(sc: SceneScript, t: float, font_cache: dict) -> Image.Image:
    img = Image.new("RGB", (W, H), WHITE)
    draw = ImageDraw.Draw(img)

    # Subtle top progress bar (thin minimalist gray line)
    prog = min(1.0, max(0.0, t / TOTAL_DURATION))
    draw.rectangle([0, 0, int(W * prog), 6], fill=RED)

    active_tip = None
    editor_uis = []

    # Collect active editor UI overlays
    seen_groups = set()
    for d in sc.drags:
        if d["group"] not in seen_groups:
            seen_groups.add(d["group"])
            _, _, ui = get_group_offset(sc, d["group"], t)
            if ui:
                editor_uis.append(ui)

    # 1. Draw all strokes up to time t
    for st in sc.strokes:
        if t < st["start"]:
            continue
        if st["vanish_at"] is not None and t >= st["vanish_at"]:
            continue
        dx, dy, _ = get_group_offset(sc, st["group"], t)
        if t >= st["end"]:
            draw_partial_polyline(draw, st["pts"], 1.0, st["color"], st["width"], dx, dy)
        else:
            frac = (t - st["start"]) / max(1e-4, st["end"] - st["start"])
            tip = draw_partial_polyline(draw, st["pts"], frac, st["color"], st["width"], dx, dy)
            if tip is not None:
                active_tip = (tip, st["color"])

    # 2. Draw on-canvas labels
    for lb in sc.labels:
        if t < lb["t_on"]:
            continue
        if lb["vanish_at"] is not None and t >= lb["vanish_at"]:
            continue
        dx, dy, _ = get_group_offset(sc, lb["group"], t)
        key = (lb["bold"], lb["size"])
        if key not in font_cache:
            font_cache[key] = load_font(FONT_BOLD if lb["bold"] else FONT_REG, lb["size"])
        font = font_cache[key]
        anchor = "mm" if lb["align"] == "center" else "lm"
        # Smooth character-by-character write reveal
        u = min(1.0, (t - lb["t_on"]) / max(0.05, lb["reveal_dur"]))
        txt = lb["text"]
        n_chars = max(1, int(math.ceil(len(txt) * u)))
        shown = txt[:n_chars]
        draw.text((lb["x"] + dx, lb["y"] + dy), shown, fill=lb["color"], font=font, anchor=anchor)

    # 3. Active single-pen tip dot (subtle, organic)
    if active_tip is not None:
        (tx, ty), col = active_tip
        draw.ellipse([tx - 6, ty - 6, tx + 6, ty + 6], fill=col)

    # 4. Editor selection / drag handles & cursor
    for ui in editor_uis:
        draw_editor_ui(draw, ui)

    # 5. B9 static gray single-line semantic caption in portrait safe area (y=1600)
    cap_font_key = (False, 40)
    if cap_font_key not in font_cache:
        font_cache[cap_font_key] = load_font(FONT_REG, 40)
    cap_font = font_cache[cap_font_key]
    for (c0, c1, ctxt) in CAPTIONS:
        if c0 <= t <= c1:
            draw.text((W / 2, 1605), ctxt, fill=CAPTION_GRAY, font=cap_font, anchor="mm")
            break

    return img


def write_srt(path: Path, max_dur: float):
    lines = []
    idx = 1
    for (c0, c1, ctxt) in CAPTIONS:
        if c0 >= max_dur:
            break
        c1_clamped = min(c1, max_dur)
        def fmt(s):
            h = int(s // 3600)
            m = int((s % 3600) // 60)
            sec = int(s % 60)
            ms = int(round((s - int(s)) * 1000))
            return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"
        lines.append(f"{idx}\n{fmt(c0)} --> {fmt(c1_clamped)}\n{ctxt}\n")
        idx += 1
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=TOTAL_DURATION, help="Render duration in seconds")
    ap.add_argument("--name", type=str, default="preview_25s", help="Output base name")
    ap.add_argument("--check-only", action="store_true", help="Only export strokes.json without rendering video")
    args = ap.parse_args()

    scenes = build_all_scenes()

    # Export B9 stroke ledger for official single-pen checker
    ledger = {
        "strokes": [
            {
                "scene": st["scene"],
                "gid": st["gid"],
                "start": st["start"],
                "end": st["end"],
            }
            for sc in scenes
            for st in sc.strokes
        ]
    }
    strokes_path = OUT_DIR / "strokes.json"
    strokes_path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Exported {len(ledger['strokes'])} single-pen strokes to {strokes_path}")

    if args.check_only:
        return

    dur = min(args.seconds, TOTAL_DURATION)
    n_frames = int(round(dur * FPS))
    sfx_wav = OUT_DIR / f"{args.name}_sfx_bed.wav"
    synth_audio_mix(scenes, dur, sfx_wav)

    srt_path = OUT_DIR / f"{args.name}.srt"
    write_srt(srt_path, dur)

    out_mp4 = OUT_DIR / f"{args.name}.mp4"
    narration_mp3 = AUDIO_DIR / "narration.mp3"

    # Pipe raw RGB frames directly into FFmpeg + mix narration & procedural SFX/bed
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
        "-t", f"{dur:.3f}", "-i", str(narration_mp3),
        "-t", f"{dur:.3f}", "-i", str(sfx_wav),
        "-filter_complex", "[1:a]volume=1.0[v];[2:a]volume=0.85[s];[v][s]amix=inputs=2:duration=longest:normalize=0[a]",
        "-map", "0:v", "-map", "[a]",
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k",
        "-movflags", "+faststart",
        str(out_mp4),
    ]

    print(f"Rendering {n_frames} frames ({dur:.2f}s) -> {out_mp4} ...")
    proc = subprocess.Popen(ffmpeg_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    font_cache = {}
    sample_frames = {}
    key_times = [2.2, 8.8, 18.5, 24.1, 29.0, 42.0, 48.0, 57.5, 66.5, 79.8, 85.5, 95.0, 102.0]

    try:
        for fi in range(n_frames):
            t = fi / FPS
            # Find active scene
            active_sc = scenes[-1]
            for sc in scenes:
                if sc.t_start <= t < sc.t_end:
                    active_sc = sc
                    break
            img = render_frame(active_sc, t, font_cache)
            proc.stdin.write(img.tobytes())
            # Save key review frames
            for kt in key_times:
                if kt <= dur and abs(t - kt) < (0.5 / FPS) and kt not in sample_frames:
                    p = OUT_DIR / f"{args.name}_frame_{kt:05.1f}s.png"
                    img.save(p)
                    sample_frames[kt] = p
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="ignore")
        rc = proc.wait()
        if rc != 0:
            print("FFmpeg error:\n", stderr[-1500:], file=sys.stderr)
            sys.exit(rc)
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()

    print(f"Done! Video: {out_mp4}")
    print(f"Saved {len(sample_frames)} inspection frames in {OUT_DIR}")


if __name__ == "__main__":
    main()
