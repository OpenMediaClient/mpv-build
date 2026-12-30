// Ported from edde746/mpv-build P5PlaneTest and CroppedPlaneTest (be4bf0d).
package com.edde746.mpv

import com.edde746.mpv.VideoRectPolicy.PictureCrop
import com.edde746.mpv.VideoRectPolicy.Rect
import org.junit.Assert.*
import org.junit.Test

class PlanePolicyTest {
    private val decoder = GpuVoPolicy.DvDecoderCandidate(
        "c2.amlogic.dv", GpuVoPolicy.DV_MIME, listOf(GpuVoPolicy.DV_PROFILE_DVHE_STN), false,
    )

    @Test
    fun onlyNativeP5SuppressesOptionalEffects() {
        val effects = setOf(GpuVoPolicy.REASON_SHADERS, GpuVoPolicy.REASON_TONE_MAP, "ambient-lighting")
        assertTrue(GpuVoPolicy.needsP5Plane(5, "dolby_vision=0,dolby_vision=1", listOf(decoder)))
        assertFalse(GpuVoPolicy.needsP5Plane(5, "dolby_vision=1,dolby_vision=0", listOf(decoder)))
        assertFalse(GpuVoPolicy.needsP5Plane(5, "", emptyList()))
        assertFalse(GpuVoPolicy.needsP5Plane(8, "", listOf(decoder)))
        for (effect in effects) assertNull(GpuVoPolicy.targetFor(setOf(effect), p5NeedsPlane = true))
        assertNull(GpuVoPolicy.targetFor(effects, p5NeedsPlane = true))
        assertEquals("gpu", GpuVoPolicy.targetFor(effects, p5NeedsPlane = false))
        for (reason in listOf(GpuVoPolicy.REASON_SW_DECODE, GpuVoPolicy.REASON_HWDEC_OFF,
                              GpuVoPolicy.REASON_FORMAT_REJECTED, GpuVoPolicy.REASON_CODEC_SW_DECODE))
            assertEquals("gpu", GpuVoPolicy.targetFor(effects + reason, p5NeedsPlane = true))
        assertEquals("gpu-next", GpuVoPolicy.targetFor(effects + GpuVoPolicy.REASON_DV_RESHAPE, p5NeedsPlane = true))
    }

    @Test
    fun croppedFrameAndVisibleOsdHaveDifferentBounds() {
        val picture = Rect(1024, 432, 0, 0, 1024, 432)
        val crop = PictureCrop(720, 576, 0, 72, 720, 432)
        assertEquals(Rect(1024, 432, 0, -72, 1024, 504), VideoRectPolicy.frameRect(picture, crop))
        assertEquals(Rect(1024, 432, 0, 1, 1024, 431), VideoRectPolicy.uncoveredRect(picture, crop))
        val none = PictureCrop(720, 576, 0, 0, 720, 576)
        assertEquals(picture, VideoRectPolicy.frameRect(picture, none))
        assertEquals(picture, VideoRectPolicy.uncoveredRect(picture, none))
        assertEquals(Rect(1024, 432, -342, 0, 1366, 432),
                     VideoRectPolicy.frameRect(picture, PictureCrop(5, 1, 1, 0, 3, 1)))
        assertTrue(VideoRectPolicy.cropLetterboxFill(crop, hdrOutput = false))
        assertFalse(VideoRectPolicy.cropLetterboxFill(crop, hdrOutput = true))
        assertFalse(VideoRectPolicy.cropLetterboxFill(none, hdrOutput = false))
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsOutOfBoundsCrop() {
        PictureCrop(1920, 1080, 1, 0, 1920, 1080)
    }
}
