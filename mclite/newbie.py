# -*- coding: utf-8 -*-
"""新手一键优化包：新建 Fabric 实例 + 自动安装精选优化模组（Modrinth 免费源）。

流程：建独立实例 → 安装 Fabric 加载器 → 逐个解析并下载精选优化模组（含依赖）。
所有模组均来自 Modrinth 公开 API，无需付费、无需实名。
"""
from . import contenthub, instances, mojang

# (Modrinth slug, 中文说明)；均为 Fabric 生态主流优化模组
CURATED = [
    ("sodium", "Sodium 渲染优化"),
    ("lithium", "Lithium 游戏逻辑优化"),
    ("ferrite-core", "FerriteCore 内存优化"),
    ("entityculling", "EntityCulling 实体剔除"),
    ("immediatelyfast", "ImmediatelyFast 即时渲染"),
    ("modernfix", "ModernFix 综合优化"),
    ("memoryleakfix", "MemoryLeakFix 内存泄漏修复"),
    ("krypton", "Krypton 网络优化"),
    ("dynamic-fps", "Dynamic FPS 后台降帧"),
]


def build_newbie_pack(cfg, mc_version, status=None, progress=None):
    """创建实例并安装优化包。

    status: 回调字符串；progress: 回调 (done, total)。
    返回 {"inst", "game_dir", "ok": [slug...], "fail": [(slug, err)...]}。
    """
    status = status or (lambda _s: None)
    mc_version = str(mc_version or "").strip()
    if not mc_version:
        raise ValueError("缺少 Minecraft 版本")

    name = "新手优化包 %s" % mc_version
    inst = instances.create(
        cfg, name, game_dir=None, icon="⚡", memory_mb=4096,
        loader_hint="fabric", switch=True,
    )
    inst["last_version"] = mc_version
    instances._save(cfg)
    game_dir = inst["game_dir"]

    status("正在安装 Fabric 加载器…")
    try:
        mojang.install_fabric(
            game_dir, mc_version,
            status=lambda s: status("Fabric：%s" % s),
        )
    except Exception as e:
        # 加载器失败不阻断模组下载；用户可稍后在版本页重装
        status("Fabric 加载器安装失败：%s（模组仍会下载）" % str(e)[:160])

    ok, fail = [], []
    total = len(CURATED)
    for i, (slug, label) in enumerate(CURATED):
        status("正在安装 %s（%d/%d）…" % (label, i + 1, total))
        try:
            contenthub.install_content(
                slug, game_dir, "mod", game_version=mc_version, loader="fabric")
            ok.append(slug)
        except Exception as e:
            fail.append((slug, str(e)[:160]))
        if progress:
            progress(i + 1, total)

    instances._save(cfg)
    status("完成：成功 %d 个，失败 %d 个" % (len(ok), len(fail)))
    return {"inst": inst, "game_dir": game_dir, "ok": ok, "fail": fail}
