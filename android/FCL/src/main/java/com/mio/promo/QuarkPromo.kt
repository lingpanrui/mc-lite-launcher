package com.mio.promo

import android.content.Context
import androidx.fragment.app.FragmentActivity

/**
 * MC Lite 里不再保留 FCL 的夸克网盘推广：本对象退化为直通壳，
 * 保留类型只是为了不牵动 MainActivity 与 UpdateChecker 的调用点。
 */
object QuarkPromo {

    @JvmStatic
    fun updateNetdiskUrl(context: Context, url: String?) {
        // 无推广，不缓存链接
    }

    fun interceptLaunch(activity: FragmentActivity, onProceed: () -> Unit) {
        onProceed()
    }
}
