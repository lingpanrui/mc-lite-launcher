package com.mclite.android

import org.json.JSONArray
import org.json.JSONObject
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.FileOutputStream
import java.io.InputStream
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.InetSocketAddress
import java.net.Socket
import java.net.URL
import java.net.URLEncoder
import java.nio.charset.StandardCharsets
import java.security.MessageDigest

// --------------------------------------------------------------------------- //
// 网络与数据：只用系统自带的 HttpURLConnection / org.json，零第三方依赖
// --------------------------------------------------------------------------- //

object Api {
    private const val UA = "MCLite-Android/1.0 (+https://github.com/lingpanrui)"
    private const val MOJANG_MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
    private const val MODRINTH = "https://api.modrinth.com/v2"
    private const val BDS_LINKS = "https://net-secondary.web.minecraft-services.net/api/v1.0/download/links"

    private fun httpText(url: String, timeout: Int = 20000): String {
        val conn = URL(url).openConnection() as HttpURLConnection
        conn.connectTimeout = timeout
        conn.readTimeout = timeout
        conn.requestMethod = "GET"
        conn.setRequestProperty("User-Agent", UA)
        try {
            val code = conn.responseCode
            if (code !in 200..299) throw IllegalStateException("HTTP $code: $url")
            return conn.inputStream.bufferedReader(StandardCharsets.UTF_8).use { it.readText() }
        } finally {
            conn.disconnect()
        }
    }

    // ------------------------------ Mojang --------------------------------- //

    data class McVersion(
        val id: String,
        val type: String,
        val released: String,
        val jsonUrl: String,
    )

    data class Manifest(val latestRelease: String, val latestSnapshot: String, val versions: List<McVersion>)

    fun mojangManifest(): Manifest {
        val root = JSONObject(httpText(MOJANG_MANIFEST))
        val latest = root.optJSONObject("latest") ?: JSONObject()
        val arr = root.optJSONArray("versions") ?: JSONArray()
        val list = ArrayList<McVersion>(arr.length())
        for (i in 0 until arr.length()) {
            val o = arr.getJSONObject(i)
            list.add(
                McVersion(
                    id = o.optString("id"),
                    type = o.optString("type"),
                    released = o.optString("releaseTime").take(10),
                    jsonUrl = o.optString("url"),
                )
            )
        }
        return Manifest(latest.optString("release"), latest.optString("snapshot"), list)
    }

    // ------------------------------ 基岩 BDS -------------------------------- //

    data class BdsLink(val version: String, val kind: String, val url: String)

    fun bdsLinks(): List<BdsLink> {
        val root = JSONObject(httpText(BDS_LINKS, 30000))
        val result = root.optJSONObject("result") ?: JSONObject()
        val links = result.optJSONArray("links") ?: JSONArray()
        val out = ArrayList<BdsLink>()
        for (i in 0 until links.length()) {
            val o = links.getJSONObject(i)
            val type = o.optString("downloadType")
            val kind = when (type) {
                "serverBedrockWindows" -> "正式版"
                "serverBedrockPreviewWindows" -> "预览版"
                else -> continue
            }
            val url = o.optString("downloadUrl")
            if (url.isEmpty()) continue
            val file = url.substringAfterLast('/')
            val ver = Regex("bedrock-server-([0-9][0-9.]*)\\.zip").find(file)?.groupValues?.get(1) ?: file
            out.add(BdsLink(ver, kind, url))
        }
        return out
    }

    // ------------------------------ Modrinth ------------------------------- //

    data class ModHit(
        val id: String,
        val slug: String,
        val title: String,
        val description: String,
        val downloads: Long,
        val iconUrl: String,
        val projectType: String,
    )

    fun searchMods(query: String, projectType: String, limit: Int = 25, index: String = "relevance"): List<ModHit> {
        val q = URLEncoder.encode(query, "UTF-8")
        val facets = URLEncoder.encode("[[\"project_type:$projectType\"]]", "UTF-8")
        val url = "$MODRINTH/search?query=$q&limit=$limit&facets=$facets&index=$index"
        val root = JSONObject(httpText(url))
        val hits = root.optJSONArray("hits") ?: JSONArray()
        val out = ArrayList<ModHit>()
        for (i in 0 until hits.length()) {
            val o = hits.getJSONObject(i)
            out.add(
                ModHit(
                    id = o.optString("project_id"),
                    slug = o.optString("slug"),
                    title = o.optString("title"),
                    description = o.optString("description"),
                    downloads = o.optLong("downloads"),
                    iconUrl = o.optString("icon_url"),
                    projectType = projectType,
                )
            )
        }
        return out
    }

    fun modrinthUrl(hit: ModHit): String {
        val kind = when (hit.projectType) {
            "mod" -> "mod"
            "shader" -> "shader"
            "resourcepack" -> "resourcepack"
            else -> "project"
        }
        return "https://modrinth.com/$kind/${hit.slug}"
    }

    // -------------------- 项目版本 / 真实下载直链 --------------------------- //

    data class ModFile(
        val name: String,
        val url: String,
        val size: Long,
        val primary: Boolean,
        val sha1: String = "",
    )

    data class ModVersion(
        val versionNumber: String,
        val gameVersions: List<String>,
        val loaders: List<String>,
        val files: List<ModFile>,
    )

    /** 拉取某个 Modrinth 项目的版本列表，里面的 files[].url 就是可直接下载的直链 */
    fun projectVersions(projectId: String, limit: Int = 6): List<ModVersion> {
        val url = "$MODRINTH/project/$projectId/version"
        val arr = JSONArray(httpText(url))
        val out = ArrayList<ModVersion>()
        for (i in 0 until minOf(arr.length(), limit)) {
            val o = arr.getJSONObject(i)
            val gv = o.optJSONArray("game_versions") ?: JSONArray()
            val ld = o.optJSONArray("loaders") ?: JSONArray()
            val files = o.optJSONArray("files") ?: JSONArray()
            val fileList = ArrayList<ModFile>()
            for (j in 0 until files.length()) {
                val f = files.getJSONObject(j)
                val hashes = f.optJSONObject("hashes")
                fileList.add(
                    ModFile(
                        name = f.optString("filename"),
                        url = f.optString("url"),
                        size = f.optLong("size"),
                        primary = f.optBoolean("primary"),
                        sha1 = hashes?.optString("sha1").orEmpty(),
                    )
                )
            }
            out.add(
                ModVersion(
                    versionNumber = o.optString("version_number").ifEmpty { o.optString("name") },
                    gameVersions = (0 until gv.length()).map { gv.optString(it) },
                    loaders = (0 until ld.length()).map { ld.optString(it) },
                    files = fileList,
                )
            )
        }
        return out
    }

    // --------------------------- Java 服务器状态 ---------------------------- //

    data class ServerStatus(
        val version: String,
        val protocol: Int,
        val online: Int,
        val max: Int,
        val motd: String,
        val latencyMs: Long,
    )

    fun pingServer(host: String, port: Int, timeout: Int = 6000): ServerStatus {
        val started = System.currentTimeMillis()
        Socket().use { socket ->
            socket.connect(InetSocketAddress(host, port), timeout)
            socket.soTimeout = timeout

            val hs = ByteArrayOutputStream()
            writeVarInt(hs, 0x00)
            writeVarInt(hs, 47)          // 1.8 协议，任何现代服务端都接受
            writeString(hs, host)
            // 握手包的 Server Port 是 unsigned short（大端 2 字节），不是 VarInt
            hs.write((port ushr 8) and 0xFF)
            hs.write(port and 0xFF)
            writeVarInt(hs, 1)           // status

            val out: OutputStream = socket.getOutputStream()
            writeVarInt(out, hs.size())
            out.write(hs.toByteArray())
            val req = ByteArrayOutputStream().apply { writeVarInt(this, 0x00) }
            writeVarInt(out, req.size())
            out.write(req.toByteArray())
            out.flush()

            val input: InputStream = socket.getInputStream()
            val length = readVarInt(input)
            if (length <= 0) throw IllegalStateException("服务端没有返回状态数据")
            val data = ByteArray(length)
            var read = 0
            while (read < length) {
                val n = input.read(data, read, length - read)
                if (n <= 0) throw IllegalStateException("连接被服务端关闭")
                read += n
            }

            val bis = ByteArrayInputStream(data)
            readVarInt(bis)                       // packet id
            val json = JSONObject(readString(bis))
            val players = json.optJSONObject("players") ?: JSONObject()
            val ver = json.optJSONObject("version") ?: JSONObject()
            val motd = stripColorCodes(flattenDescription(json.opt("description")))
            return ServerStatus(
                version = ver.optString("name"),
                protocol = ver.optInt("protocol", -1),
                online = players.optInt("online"),
                max = players.optInt("max"),
                motd = motd.ifEmpty { "（无描述）" },
                latencyMs = System.currentTimeMillis() - started,
            )
        }
    }

    /** 去掉 Minecraft MOTD 里的 § 颜色码（§ 后接一个字符），便于纯文本展示。 */
    fun stripColorCodes(text: String): String =
        text.replace(Regex("§."), "").replace(Regex("\\u00a7."), "").trim()

    private fun flattenDescription(node: Any?): String {
        return when (node) {
            null -> ""
            is String -> node
            is JSONObject -> {
                val sb = StringBuilder(node.optString("text"))
                val extra = node.optJSONArray("extra")
                if (extra != null) {
                    for (i in 0 until extra.length()) {
                        sb.append(flattenDescription(extra.get(i)))
                    }
                }
                sb.toString()
            }
            is JSONArray -> {
                val sb = StringBuilder()
                for (i in 0 until node.length()) sb.append(flattenDescription(node.get(i)))
                sb.toString()
            }
            else -> node.toString()
        }
    }

    // --------------------- 加入卡片解析 / 一致性校验 ----------------------- //

    data class JoinCard(
        val host: String,
        val port: Int,
        val mcVersion: String,
        val loader: String,
        val modsHash: String,
        val onlineMode: Boolean?,
        val rawAddress: String,
    )

    data class ConsistencyIssue(
        val field: String,
        val local: String,
        val card: String,
        val message: String,
    )

    data class ConsistencyResult(val ok: Boolean, val issues: List<ConsistencyIssue>)

    /** 与桌面版 mclite/online.py normalize_loader 同规则。 */
    fun normalizeLoader(raw: String?): String {
        val s = (raw ?: "").trim().lowercase()
        return when {
            s.isEmpty() || s.contains("vanilla") || s.contains("原版") ||
                s.contains("未知") || s == "none" -> "vanilla"
            s.contains("neoforge") -> "neoforge"
            s.contains("fabric") -> "fabric"
            s.contains("forge") -> "forge"
            s.contains("quilt") -> "quilt"
            else -> s
        }
    }

    private fun afterColon(line: String): String {
        val a = line.indexOf(':')
        val c = line.indexOf('：')
        val idx = when {
            a < 0 -> c
            c < 0 -> a
            else -> minOf(a, c)
        }
        if (idx < 0) return ""
        return line.substring(idx + 1).trim()
    }

    /**
     * 容错解析桌面版 v1.9 生成的多行加入卡片，也兼容单行 `IP:端口`。
     * 解析不出 host:port 时返回 null（调用方提示格式不对）。
     */
    fun parseJoinCard(text: String?): JoinCard? {
        val raw = text?.trim().orEmpty()
        if (raw.isEmpty()) return null

        val addrMatch = Regex("([A-Za-z0-9][A-Za-z0-9.\\-_]*):(\\d{2,5})").find(raw)
            ?: return null
        val host = addrMatch.groupValues[1]
        val port = addrMatch.groupValues[2].toIntOrNull()?.takeIf { it in 1..65535 } ?: 25565

        var mcVersion = ""
        var loader = ""
        var modsHash = ""
        var onlineMode: Boolean? = null

        raw.lineSequence().forEach { line ->
            val l = line.trim()
            when {
                l.contains("目标版本") -> {
                    var v = afterColon(l).substringBefore("（").substringBefore("(").trim()
                    if (v.startsWith("未知") || v.isEmpty()) v = ""
                    mcVersion = v
                }
                l.contains("加载器") -> loader = normalizeLoader(afterColon(l))
                l.contains("短哈希") || l.contains("模组清单") -> {
                    val h = Regex("[0-9a-fA-F]{8}").find(afterColon(l))?.value?.lowercase()
                    modsHash = if (h != null && !afterColon(l).contains("无模组")) h else ""
                }
                l.contains("online-mode", ignoreCase = true) || l.contains("离线模式") -> {
                    val low = l.lowercase()
                    onlineMode = when {
                        low.contains("false") -> false
                        low.contains("true") -> true
                        else -> null
                    }
                }
            }
        }

        return JoinCard(
            host = host,
            port = port,
            mcVersion = mcVersion,
            loader = loader,
            modsHash = modsHash,
            onlineMode = onlineMode,
            rawAddress = "$host:$port",
        )
    }

    /** 与桌面版 consistency_check 同规则：任一为空则跳过该项，不臆断。 */
    fun compareCard(
        localVersion: String,
        localLoader: String,
        localModsHash: String,
        card: JoinCard,
    ): ConsistencyResult {
        val issues = ArrayList<ConsistencyIssue>()
        val lv = localVersion.trim()
        val cv = card.mcVersion.trim()
        if (lv.isNotEmpty() && cv.isNotEmpty() && lv != cv) {
            issues.add(
                ConsistencyIssue(
                    "mc_version", lv, cv,
                    "MC 版本不一致：本地 $lv / 房间 $cv，连上会被拒绝或崩溃",
                )
            )
        }
        val ll = normalizeLoader(localLoader)
        val cl = normalizeLoader(card.loader)
        if (ll != "vanilla" && cl != "vanilla" && ll != cl) {
            issues.add(
                ConsistencyIssue(
                    "loader", ll, cl,
                    "加载器不一致：本地 $ll / 房间 $cl，模组无法互通",
                )
            )
        }
        val lh = localModsHash.trim().lowercase()
        val ch = card.modsHash.trim().lowercase()
        if (lh.isNotEmpty() && ch.isNotEmpty() && lh != ch) {
            issues.add(
                ConsistencyIssue(
                    "mods_hash", lh, ch,
                    "模组清单不一致（短哈希 $lh vs $ch），你俩模组不一样，连上会崩",
                )
            )
        }
        return ConsistencyResult(issues.isEmpty(), issues)
    }

    /** 生成可复制/分享的完整加入说明（与桌面卡片字段对齐）。 */
    fun cardShareText(card: JoinCard): String = buildString {
        appendLine("【MC Lite 联机加入卡片】")
        appendLine("服务器地址：${card.rawAddress}")
        appendLine("目标版本：${card.mcVersion.ifEmpty { "未知（请与房主确认）" }}")
        appendLine("加载器：${card.loader.ifEmpty { "原版/未知" }}")
        appendLine("模组清单短哈希：${card.modsHash.ifEmpty { "无模组/未计算" }}")
        appendLine(
            "离线模式 online-mode：" + when (card.onlineMode) {
                true -> "true（正版验证服务器）"
                false -> "false（离线服，无需正版账号）"
                null -> "未知"
            }
        )
        appendLine("加入方式：多人游戏 → 添加服务器（或直接连接）→ 粘贴地址 ${card.rawAddress}")
    }

    // --------------------------- Modrinth 真实下载 -------------------------- //

    data class DownloadResult(
        val ok: Boolean,
        val file: File?,
        val sha1Actual: String,
        val sha1Expected: String,
        val message: String,
        val cancelled: Boolean = false,
    )

    /**
     * 流式下载到 dest（先写 .part，成功后原子改名），边下边算 SHA-1。
     * isCancelled 返回 true 时尽快中止并清理临时文件。
     */
    fun downloadFile(
        url: String,
        dest: File,
        expectedSha1: String?,
        onProgress: (downloaded: Long, total: Long) -> Unit,
        isCancelled: () -> Boolean,
    ): DownloadResult {
        var conn: HttpURLConnection? = null
        try {
            conn = (URL(url).openConnection() as HttpURLConnection).apply {
                connectTimeout = 20000
                readTimeout = 60000
                requestMethod = "GET"
                setRequestProperty("User-Agent", UA)
                instanceFollowRedirects = true
            }
            val code = conn.responseCode
            if (code !in 200..299) {
                return DownloadResult(false, null, "", expectedSha1.orEmpty(), "HTTP $code")
            }
            val total = conn.contentLengthLong
            dest.parentFile?.mkdirs()
            val tmp = File(dest.parentFile, dest.name + ".part")
            var downloaded = 0L
            val md = MessageDigest.getInstance("SHA-1")
            var lastCb = 0L
            conn.inputStream.use { input ->
                FileOutputStream(tmp).use { out ->
                    val buf = ByteArray(8192)
                    while (true) {
                        if (isCancelled()) {
                            out.flush()
                            tmp.delete()
                            return DownloadResult(false, null, "", expectedSha1.orEmpty(), "已取消", cancelled = true)
                        }
                        val n = input.read(buf)
                        if (n <= 0) break
                        out.write(buf, 0, n)
                        md.update(buf, 0, n)
                        downloaded += n
                        val now = System.currentTimeMillis()
                        if (now - lastCb > 200) {
                            lastCb = now
                            onProgress(downloaded, total)
                        }
                    }
                }
            }
            onProgress(downloaded, total)
            val actual = md.digest().joinToString("") { "%02x".format(it) }
            val exp = expectedSha1?.trim().orEmpty().lowercase()
            if (exp.isNotEmpty() && actual != exp) {
                tmp.delete()
                return DownloadResult(false, null, actual, exp, "sha1 校验失败：实际 $actual / 期望 $exp")
            }
            if (dest.exists()) dest.delete()
            if (!tmp.renameTo(dest)) {
                tmp.copyTo(dest, overwrite = true)
                tmp.delete()
            }
            return DownloadResult(true, dest, actual, exp, "下载完成")
        } catch (e: Exception) {
            runCatching {
                dest.parentFile?.listFiles()?.forEach { f ->
                    if (f.name.endsWith(".part")) f.delete()
                }
            }
            return DownloadResult(false, null, "", expectedSha1.orEmpty(), "下载失败：${e.message ?: e.javaClass.simpleName}")
        } finally {
            conn?.disconnect()
        }
    }

    fun formatBytes(n: Long): String = when {
        n >= 1024L * 1024 * 1024 -> "%.2f GB".format(n / 1024.0 / 1024 / 1024)
        n >= 1024L * 1024 -> "%.1f MB".format(n / 1024.0 / 1024)
        n >= 1024L -> "%.1f KB".format(n / 1024.0)
        else -> "$n B"
    }

    // ------------------------------ varint --------------------------------- //

    private fun writeVarInt(out: OutputStream, value: Int) {
        var v = value
        while (true) {
            if (v and 0x7F.inv() == 0) {
                out.write(v)
                return
            }
            out.write((v and 0x7F) or 0x80)
            v = v ushr 7
        }
    }

    private fun writeVarInt(out: ByteArrayOutputStream, value: Int) {
        var v = value
        while (true) {
            if (v and 0x7F.inv() == 0) {
                out.write(v)
                return
            }
            out.write((v and 0x7F) or 0x80)
            v = v ushr 7
        }
    }

    private fun readVarInt(input: InputStream): Int {
        var result = 0
        var shift = 0
        while (true) {
            val b = input.read()
            if (b < 0) throw IllegalStateException("数据不完整")
            result = result or ((b and 0x7F) shl shift)
            if (b and 0x80 == 0) return result
            shift += 7
            if (shift > 35) throw IllegalStateException("varint 过长")
        }
    }

    private fun writeString(out: ByteArrayOutputStream, text: String) {
        val bytes = text.toByteArray(StandardCharsets.UTF_8)
        writeVarInt(out, bytes.size)
        out.write(bytes)
    }

    private fun readString(input: InputStream): String {
        val len = readVarInt(input)
        if (len <= 0 || len > 32767 * 4) return ""
        val bytes = ByteArray(len)
        var read = 0
        while (read < len) {
            val n = input.read(bytes, read, len - read)
            if (n <= 0) throw IllegalStateException("字符串读取失败")
            read += n
        }
        return String(bytes, StandardCharsets.UTF_8)
    }
}
