#!/usr/bin/env python3
"""Generate continuous Chinese narration with Edge-TTS and export exact timestamps."""
import asyncio
import json
from pathlib import Path
import edge_tts

VOICE = "zh-CN-YunxiNeural"

# Continuous narration script (natural 1x speed, zero style hacks)
NARRATION_TEXT = (
    "学Blender还在死磕布线、拓扑、手工雕模型？"
    "其实换个思路，让AI干脏活累活，你只管当3D导演。"
    "第一种，最常用的AI资产摆盘。"
    "先用AI画一张白底参考图，丢进混元3D、Tripo或Meshy，直接出带贴图的GLB模型。"
    "导入Blender摆好位置、打上灯光，出图、出片，甚至导出STL做3D打印都行。"
    "第二种，动口不动手。"
    "Blender底层全支持Python。"
    "轻量玩法是让AI写一段脚本，切到Scripting页面粘贴运行，建筑群、展台瞬间生成；"
    "进阶直接接Blender MCP，边聊天边实时改光影、调机位。"
    "第三种，分镜与概念图神器。"
    "不用把模型做细，在Blender里用最简单的方块、圆柱搭出透视、焦段和光影方向，"
    "导出白模或深度图，再丢给AI重绘。"
    "多机位空间透视稳得一批，直接变写实大片。"
    "第四种，快速拍短片。"
    "跳过痛苦的手工绑骨和K帧，把AI生成的T-Pose角色传到Mixamo或AccuRIG，"
    "一键自动绑骨、套上走路、挥剑动作，导出FBX放回Blender，架好相机就能渲染动画短片。"
    "最后记住这套极简导演快捷键就够用："
    "G移动、R旋转、S缩放，小键盘0切相机，F12渲染出图。"
    "把Blender当成你的3D摄影棚，点赞收藏，下次直接上手试！"
)


async def main():
    out_dir = Path(__file__).resolve().parent / "audio"
    out_dir.mkdir(parents=True, exist_ok=True)
    mp3_path = out_dir / "narration.mp3"
    timings_path = out_dir / "narration_timings.json"

    communicate = edge_tts.Communicate(NARRATION_TEXT, VOICE, boundary="WordBoundary")
    boundaries = []
    with open(mp3_path, "wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                boundaries.append({
                    "type": chunk["type"],
                    "offset_s": round(chunk["offset"] / 10_000_000, 4),
                    "duration_s": round(chunk["duration"] / 10_000_000, 4),
                    "text": chunk["text"],
                })

    data = {
        "voice": VOICE,
        "text": NARRATION_TEXT,
        "boundaries": boundaries,
    }
    timings_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved {mp3_path} and {timings_path} ({len(boundaries)} boundaries)")


if __name__ == "__main__":
    asyncio.run(main())
