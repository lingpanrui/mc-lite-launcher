package com.tungsten.fcl.upgrade;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.SharedPreferences;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.util.Base64;
import android.widget.Toast;

import com.google.gson.reflect.TypeToken;
import com.mio.promo.QuarkPromo;
import com.tungsten.fcl.R;
import com.tungsten.fclcore.task.Schedulers;
import com.tungsten.fclcore.task.Task;
import com.tungsten.fclcore.util.gson.JsonUtils;
import com.tungsten.fclcore.util.io.NetworkUtils;
import com.tungsten.fcllibrary.util.LocaleUtils;

import org.json.JSONObject;

import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

public class UpdateChecker {

    // 更新源回到安卓端 1.11.1 用的那套：读 MC Lite 自己的 android-version.json
    // （单对象结构：version / version_code / notes / apk_url / size / sha256）。
    public static final String UPDATE_CHECK_URL_API =
            "https://api.github.com/repos/lingpanrui/mc-lite-launcher/contents/android-version.json";
    public static final String UPDATE_CHECK_URL_CN =
            "https://fastly.jsdelivr.net/gh/lingpanrui/mc-lite-launcher@main/android-version.json";
    public static final String UPDATE_CHECK_URL =
            "https://raw.githubusercontent.com/lingpanrui/mc-lite-launcher/main/android-version.json";
    // 安卓端 1.12.0 起用的老版本表（数组结构），仅作最后兜底，避免新源全挂时彻底没法检测
    public static final String UPDATE_CHECK_URL_MAP =
            "https://raw.githubusercontent.com/lingpanrui/mc-lite-launcher/main/version_map.json";

    /** 按语言挑尝试顺序：中文先走国内 CDN，英文先走 raw；api.github.com 不经过 CDN 缓存，放中间 */
    private static String[] candidateUrls(Context context) {
        if (LocaleUtils.isChinese(context)) {
            return new String[]{UPDATE_CHECK_URL_CN, UPDATE_CHECK_URL_API, UPDATE_CHECK_URL, UPDATE_CHECK_URL_MAP};
        }
        return new String[]{UPDATE_CHECK_URL, UPDATE_CHECK_URL_API, UPDATE_CHECK_URL_CN, UPDATE_CHECK_URL_MAP};
    }

    /** api.github.com 的 contents 接口把 JSON 包在 {content: base64} 里，这里拆出来 */
    private static String unwrapContentsApi(String url, String body) {
        if (url == null || !url.contains("api.github.com")) {
            return body;
        }
        try {
            JSONObject wrapper = new JSONObject(body);
            String b64 = wrapper.optString("content", "").replace("\n", "").replace("\r", "");
            if (b64.isEmpty()) {
                return null;
            }
            return new String(Base64.decode(b64, Base64.DEFAULT), StandardCharsets.UTF_8);
        } catch (Exception e) {
            return null;
        }
    }

    /** 依次尝试各源，返回第一个能取到的 JSON 正文；全部失败时抛最后一次异常 */
    private static String fetchText(Context context) throws Exception {
        Exception last = null;
        for (String url : candidateUrls(context)) {
            try {
                String res = NetworkUtils.doGet(NetworkUtils.toURL(url));
                if (res == null || res.trim().isEmpty()) {
                    continue;
                }
                String body = unwrapContentsApi(url, res);
                if (body != null && !body.trim().isEmpty()) {
                    return body;
                }
            } catch (Exception e) {
                last = e;
            }
        }
        throw last != null ? last : new IllegalStateException("empty version source");
    }

    /** android-version.json 对应的单对象结构 */
    private static class AndroidVersion {
        String version;
        int version_code;
        String notes;
        String apk_url;
        String published_at;
        String tag;
        String html_url;
    }

    /** 新版单对象与老版本表数组两种结构都解析成同一个 RemoteVersion 列表 */
    private static List<RemoteVersion> parseVersions(String body) {
        String text = body == null ? "" : body.trim();
        if (text.startsWith("[")) {
            ArrayList<RemoteVersion> arr = JsonUtils.GSON.fromJson(text, new TypeToken<ArrayList<RemoteVersion>>() {
            }.getType());
            return arr == null ? new ArrayList<>() : arr;
        }
        AndroidVersion v = JsonUtils.GSON.fromJson(text, AndroidVersion.class);
        List<RemoteVersion> out = new ArrayList<>();
        if (v == null || v.version == null || v.apk_url == null || v.apk_url.isEmpty()) {
            return out;
        }
        ArrayList<RemoteVersion.Description> desc = new ArrayList<>();
        String notes = (v.notes == null || v.notes.isEmpty()) ? "（这次更新没有写说明）" : v.notes;
        desc.add(new RemoteVersion.Description("zh_CN", notes));
        String date = v.published_at == null ? "" : v.published_at;
        // 网盘链接留空：新版走 GitHub Release 直链，弹窗里不再显示"网盘下载"按钮
        out.add(new RemoteVersion("release", v.version_code, v.version, date, desc, v.apk_url, ""));
        return out;
    }

    private static List<RemoteVersion> fetchVersions(Context context) throws Exception {
        List<RemoteVersion> versions = parseVersions(fetchText(context));
        if (versions.isEmpty()) {
            throw new IllegalStateException("version source has no usable entry");
        }
        return versions;
    }

    private static UpdateChecker instance;

    public static UpdateChecker getInstance() {
        if (instance == null) {
            instance = new UpdateChecker();
        }
        return instance;
    }

    /** 检查更新进行中：同步 CAS 置位，快速连点在异步任务起跑前即被忽略 */
    private final AtomicBoolean checking = new AtomicBoolean(false);

    /** 拉取当前版本更新内容进行中：同上防抖 */
    private final AtomicBoolean changelogLoading = new AtomicBoolean(false);

    public boolean isChecking() {
        return checking.get();
    }

    public UpdateChecker() {

    }

    public Task<?> checkManually(Context context) {
        return check(context, true, true);
    }

    /**
     * 拉取版本信息并弹出当前版本的更新内容（设置页"查看更新内容"入口）。
     * 版本表中没有当前版本条目（官方下架或自定义构建）时给出提示。
     */
    public Task<?> showCurrentChangelog(Context context) {
        if (!changelogLoading.compareAndSet(false, true)) {
            return Task.runAsync(() -> {
            });
        }
        return Task.runAsync(() -> {
            try {
                List<RemoteVersion> versions = fetchVersions(context);
                RemoteVersion current = versions.stream()
                        .filter(version -> version.getVersionCode() == getCurrentVersionCode(context))
                        .findFirst()
                        .orElse(null);
                if (current == null || current.getDescription() == null || current.getDescription().isEmpty()) {
                    Schedulers.androidUIThread().execute(() -> Toast.makeText(context, context.getString(R.string.update_changelog_not_found), Toast.LENGTH_SHORT).show());
                    return;
                }
                Schedulers.androidUIThread().execute(() -> new ChangelogDialog(context, current).show());
            } catch (Exception e) {
                Schedulers.androidUIThread().execute(() -> Toast.makeText(context, context.getString(R.string.update_not_exist), Toast.LENGTH_SHORT).show());
            } finally {
                changelogLoading.set(false);
            }
        });
    }

    public Task<?> checkAuto(Context context) {
        return check(context, false, false);
    }

    public Task<?> check(Context context, boolean showBeta, boolean showAlert) {
        if (!checking.compareAndSet(false, true)) {
            return Task.runAsync(() -> {
            });
        }
        return Task.runAsync(() -> {
            try {
                if (showAlert) {
                    Schedulers.androidUIThread().execute(() -> Toast.makeText(context, context.getString(R.string.update_checking), Toast.LENGTH_SHORT).show());
                }
                List<RemoteVersion> versions = fetchVersions(context);
                // 顺带缓存最新网盘链接，供夸克网盘推广弹窗使用；没有网盘链接就不喂空值
                versions.stream()
                        .max(Comparator.comparingInt(RemoteVersion::getVersionCode))
                        .map(RemoteVersion::getNetdiskUrl)
                        .filter(url -> url != null && !url.trim().isEmpty())
                        .ifPresent(url -> QuarkPromo.updateNetdiskUrl(context, url));
                for (RemoteVersion version : versions) {
                    if (version.getVersionCode() > getCurrentVersionCode(context)) {
                        if (showBeta || !version.isBeta()) {
                            if (showBeta || !isIgnore(context, version.getVersionCode())) {
                                showUpdateDialog(context, version);
                            }
                            return;
                        }
                    }
                }
                if (showAlert) {
                    Schedulers.androidUIThread().execute(() -> Toast.makeText(context, context.getString(R.string.update_not_exist), Toast.LENGTH_SHORT).show());
                }
            } catch (Exception e) {
                if (showAlert) {
                    Schedulers.androidUIThread().execute(() -> Toast.makeText(context, context.getString(R.string.update_not_exist), Toast.LENGTH_SHORT).show());
                }
            } finally {
                checking.set(false);
            }
        });
    }

    public static int getCurrentVersionCode(Context context) {
        PackageManager pm = context.getPackageManager();
        try {
            PackageInfo packageInfo = pm.getPackageInfo(context.getPackageName(), 0);
            return packageInfo.versionCode;
        } catch (PackageManager.NameNotFoundException e) {
            e.printStackTrace();
            throw new IllegalStateException("Can't get current version code");
        }
    }

    private void showUpdateDialog(Context context, RemoteVersion version) {
        Schedulers.androidUIThread().execute(() -> {
            UpdateDialog dialog = new UpdateDialog(context, version);
            dialog.show();
        });
    }

    public static boolean isIgnore(Context context, int code) {
        SharedPreferences sharedPreferences = context.getSharedPreferences("launcher", Context.MODE_PRIVATE);
        return sharedPreferences.getInt("ignore_update", -1) == code;
    }

    public static void setIgnore(Context context, int code) {
        SharedPreferences sharedPreferences = context.getSharedPreferences("launcher", Context.MODE_PRIVATE);
        @SuppressLint("CommitPrefEdits") SharedPreferences.Editor editor = sharedPreferences.edit();
        editor.putInt("ignore_update", code);
        editor.apply();
    }

}
