// Adapted from edde746/mpv-build's Android OsdPlaneOptions.kt (be4bf0d).
package com.edde746.mpv

private val mediaTekHardware = Regex("mt[0-9]{4}[a-z]?")

/** Defaults for the MediaCodec subtitle plane on Android TV. Before API 31 only the board name is available. */
internal fun tvOsdOptions(socManufacturer: String?, hardware: String, manufacturer: String): Map<String, String> {
    val board = hardware.lowercase()
    val vendor = socManufacturer?.lowercase()?.takeUnless { it.isBlank() || it == "unknown" } ?: when {
        mediaTekHardware.matches(board) -> "mediatek"
        board == "amlogic" || board.startsWith("meson") -> "amlogic"
        else -> null
    }
    return buildMap {
        // The video plane arrives one refresh later than graphics. Repeating the delayed
        // plane cures judder on Amlogic but can cost video frames on MediaTek TVs.
        if (vendor == "amlogic" || vendor == "mediatek") put("vo-mediacodec-osd-vsync-delay", "1")
        if (vendor == "mediatek") put("vo-mediacodec-osd-repeat", "no")

        // Opaque black can turn grey over HDR on Sony and non-Amazon Amlogic displays.
        if (manufacturer.equals("Sony", ignoreCase = true) ||
            (vendor == "amlogic" && !manufacturer.equals("Amazon", ignoreCase = true))
        ) put("vo-mediacodec-letterbox-fill", "no")
    }
}
