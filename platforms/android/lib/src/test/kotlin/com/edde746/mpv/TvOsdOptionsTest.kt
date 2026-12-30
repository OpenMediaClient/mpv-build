package com.edde746.mpv

import org.junit.Assert.assertEquals
import org.junit.Test

class TvOsdOptionsTest {
    private val delay = "vo-mediacodec-osd-vsync-delay" to "1"
    private val noRepeat = "vo-mediacodec-osd-repeat" to "no"
    private val transparent = "vo-mediacodec-letterbox-fill" to "no"

    @Test
    fun mediaTekKeepsDelayWithoutRepeatedSwaps() {
        assertEquals(mapOf(delay, noRepeat), tvOsdOptions("MediaTek", "mt9676", "Hisense"))
        assertEquals(mapOf(delay, noRepeat), tvOsdOptions(null, "mt8695d", "Amazon"))
        assertEquals(mapOf(delay, noRepeat), tvOsdOptions("unknown", "MT8696", "Google"))
    }

    @Test
    fun sonyUsesTransparentBarsEvenOnMediaTek() {
        assertEquals(mapOf(delay, noRepeat, transparent), tvOsdOptions(null, "mt5891", "Sony"))
        assertEquals(mapOf(transparent), tvOsdOptions("Qualcomm", "qcom", "SONY"))
    }

    @Test
    fun amlogicKeepsRepeatedSwapsAndAmazonKeepsOpaqueBlack() {
        assertEquals(mapOf(delay, transparent), tvOsdOptions("Amlogic", "amlogic", "SEI"))
        assertEquals(mapOf(delay, transparent), tvOsdOptions(null, "meson8", "Xiaomi"))
        assertEquals(mapOf(delay), tvOsdOptions("Amlogic", "amlogic", "Amazon"))
    }

    @Test
    fun otherDevicesKeepTheNativeDefaults() {
        assertEquals(emptyMap<String, String>(), tvOsdOptions("NVIDIA", "tegra", "NVIDIA"))
        assertEquals(emptyMap<String, String>(), tvOsdOptions(null, "mtk", "Generic"))
    }
}
