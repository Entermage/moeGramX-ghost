package androidx.media3.exoplayer.mediacodec

data class MediaCodecInfo(
  @JvmField val name: String,
  @JvmField val mimeType: String
)

fun interface MediaCodecSelector {
  fun getDecoderInfos(
    mimeType: String,
    requiresSecureDecoder: Boolean,
    requiresTunnelingDecoder: Boolean
  ): List<MediaCodecInfo>

  companion object {
    @JvmField
    val DEFAULT = MediaCodecSelector { _, _, _ -> emptyList() }
  }
}

object MediaCodecUtil {
  @JvmStatic
  fun getAlternativeCodecMimeType(format: androidx.media3.common.Format): String? = null
}
