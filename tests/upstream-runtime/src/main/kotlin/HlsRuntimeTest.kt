import android.net.Uri
import android.os.Build
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.decoder.vp9.VpxLibrary
import org.drinkless.tdlib.TdApi
import androidx.media3.exoplayer.mediacodec.MediaCodecInfo
import tgx.player.OriginalVideoFailures
import tgx.player.VideoDecoderSelector
import tgx.player.VideoDecoderSupport
import tgx.td.data.HlsPath
import tgx.td.data.HlsVideo

private var checks = 0
private fun expect(value: Boolean, name: String) { check(value) { name }; checks++ }
fun main() {
  val codecs = mapOf("h264" to "avc1", "h265" to "hvc1", "av1" to "av01", "vp8" to "vp08", "vp9" to "vp09")
  codecs.forEach { (input, output) ->
    expect(HlsVideo.toRfc6381CodecString(input) == output, "codec $input")
    expect(HlsVideo.toSampleMimeType(input) != null, "MIME argument $input")
  }
  for (codec in listOf("avc1.640028", "hvc1.1.6.L93.B0", "vp09.00.10.08", "av01.0.08M.08", "unknown", "")) {
    expect(HlsVideo.toRfc6381CodecString(codec) == codec, "preserve $codec")
  }
  expect(HlsVideo.toRfc6381CodecString(null) == null, "null codec")
  expect(HlsVideo.toSampleMimeType(null) == null, "null MIME")
  expect(HlsVideo.toSampleMimeType("avc1.640028") == "video/avc", "profile MIME")
  val minimums = mapOf("h264" to 11, "avc1.640028" to 11, "avc3" to 11,
    "h265" to 21, "hevc" to 21, "hvc1.1.6.L93.B0" to 21, "hev1" to 21,
    "vp8" to 14, "vp08" to 14, "vp9" to 19, "vp09.00.10.08" to 19,
    "av1" to 29, "av01.0.08M.08" to 29)
  minimums.forEach { (codec, minimum) ->
    Build.VERSION.SDK_INT = minimum - 1
    expect(!HlsVideo.isCodecSupported(codec, true), "unsupported $codec")
    Build.VERSION.SDK_INT = minimum
    expect(HlsVideo.isCodecSupported(codec, true), "supported $codec")
  }
  Build.VERSION.SDK_INT = 18
  VpxLibrary.available = true
  expect(HlsVideo.isCodecSupported("vp09.00.10.08", true), "native VP9 fallback")
  VpxLibrary.available = false
  expect(HlsVideo.isCodecSupported("future-codec", false), "permissive unknown")
  expect(runCatching { HlsVideo.isCodecSupported("future-codec", true) }.isFailure, "strict unknown")
  val videos = codecs.keys.mapIndexed { i, codec ->
    TdApi.AlternativeVideo(i.toLong() + 1, 640, 360, codec, TdApi.File(i + 100), TdApi.File(i + 200))
  }.toTypedArray()
  Build.VERSION.SDK_INT = 35
  val hls = HlsVideo(TdApi.Video(TdApi.File(10)), videos)
  val playlist = hls.multivariantPlaylistData(true)
  codecs.values.forEach { expect(playlist.contains("CODECS=\"$it\""), "playlist $it") }
  expect(playlist.startsWith("#EXTM3U\n") && playlist.endsWith("#EXT-X-ENDLIST\n"), "playlist boundaries")
  expect(playlist.split("#EXT-X-STREAM-INF:").size - 1 == 5, "all variants")
  expect(hls.findVideoFileIdByStreamId(2) == 201, "stream lookup")
  expect(HlsPath.fromUri(Uri.parse(HlsPath(videos[0]).toString())) == HlsPath(videos[0]), "path round trip")
  Build.VERSION.SDK_INT = 28
  expect(!hls.multivariantPlaylistData(true).contains("CODECS=\"av01\""), "exclude unsupported AV1")
  val onlyAv1 = HlsVideo(TdApi.Video(TdApi.File(10)), arrayOf(videos[2]))
  expect(!onlyAv1.hasSupportedCodecs(), "no supported variants")
  expect(runCatching { onlyAv1.multivariantPlaylistData(true) }.isFailure, "reject unsupported variants")
  expect(HlsVideo(TdApi.Video(TdApi.File(1), 0), arrayOf(videos[0])).multivariantPlaylistData(true).contains("BANDWIDTH=1000000"), "zero duration")
  for (codec in listOf("hevc", "HEVC", " H265 ")) {
    expect(HlsVideo.toRfc6381CodecString(codec) == "hvc1", "HEVC alias $codec")
    expect(HlsVideo.toSampleMimeType(codec) == "video/hevc", "real Media3 HEVC MIME $codec")
    Build.VERSION.SDK_INT = 20
    expect(!HlsVideo.isCodecSupported(codec, true), "HEVC API gate $codec")
  }
  for ((input, output) in mapOf("H264.640028" to "avc1.640028",
    "h265.1.6.L93.B0" to "hvc1.1.6.L93.B0", "AV1.0.08M.08" to "av01.0.08M.08",
    " VP9.00.10.08 " to "vp09.00.10.08", "AVC1.640028" to "avc1.640028")) {
    expect(HlsVideo.toRfc6381CodecString(input) == output, "profile alias $input")
    expect(HlsVideo.toSampleMimeType(input) != null, "real Media3 profile MIME $input")
  }
  for ((size, expected) in listOf(0L to 1000000, -1L to 1000000, 1L to 1,
    5_000_000_000L to Int.MAX_VALUE, Long.MAX_VALUE to Int.MAX_VALUE)) {
    val variant = videos[0].copy(video = TdApi.File(200, size))
    Build.VERSION.SDK_INT = 35
    val data = HlsVideo(TdApi.Video(TdApi.File(1), 10), arrayOf(variant)).multivariantPlaylistData(true)
    expect(data.contains("BANDWIDTH=$expected,"), "nonzero bounded bandwidth for $size")
  }
  // Hardware-claimed vs software-claimed vs SDK fallback selection (63ff6e6a + beeea77b)
  Build.VERSION.SDK_INT = 35
  val hwAvcOnly = VideoDecoderSupport { mime, w, h, hw ->
    hw && mime == MimeTypes.VIDEO_H264 && w <= 1920 && h <= 1080
  }
  expect(hls.playableVideos(hwAvcOnly, true).map { it.codec } == listOf("h264"), "hardware-claimed filter")
  expect(hls.multivariantPlaylistData(hwAvcOnly, true).contains("CODECS=\"avc1\""), "hardware playlist avc1")
  expect(!hls.multivariantPlaylistData(hwAvcOnly, true).contains("CODECS=\"hvc1\""), "hardware playlist excludes non-hw")
  expect(hls.canReplaceOriginal(hwAvcOnly, isConnectedOrUpdating = true), "canReplaceOriginal when connected and hw claims")
  expect(!hls.canReplaceOriginal(hwAvcOnly, isConnectedOrUpdating = false), "cannot replace original when offline")
  val swVp9Only = VideoDecoderSupport { mime, _, _, hw ->
    !hw && mime == MimeTypes.VIDEO_VP9
  }
  expect(!hls.canReplaceOriginal(swVp9Only, isConnectedOrUpdating = true), "software-only does not replace original")
  expect(hls.playableVideos(swVp9Only, true).map { it.codec } == listOf("vp9"), "software-claimed fallback")

  // OriginalVideoFailures two-strike transient vs single-strike format error + LRU cap
  val failures = OriginalVideoFailures()
  failures.addSoftwareDecoder("")
  expect(!failures.isRemembered(""), "empty uniqueId ignored")
  failures.addSoftwareDecoder("vid-sw")
  expect(!failures.isRemembered("vid-sw"), "first software decode not yet remembered")
  failures.addSoftwareDecoder("vid-sw")
  expect(failures.isRemembered("vid-sw"), "second software decode remembered")
  failures.addDecoderError("vid-transient", PlaybackException.ERROR_CODE_DECODING_FAILED)
  expect(!failures.isRemembered("vid-transient"), "first transient decoder error not remembered")
  failures.addDecoderError("vid-transient", PlaybackException.ERROR_CODE_DECODING_FAILED)
  expect(failures.isRemembered("vid-transient"), "second transient decoder error remembered")
  failures.addDecoderError("vid-exceeds", PlaybackException.ERROR_CODE_DECODING_FORMAT_EXCEEDS_CAPABILITIES)
  expect(failures.isRemembered("vid-exceeds"), "exceeds capabilities remembered immediately")
  failures.addDecoderError("vid-unsupported", PlaybackException.ERROR_CODE_DECODING_FORMAT_UNSUPPORTED)
  expect(failures.isRemembered("vid-unsupported"), "unsupported format remembered immediately")
  for (idx in 0 until 70) {
    failures.addDecoderError("cap-$idx", PlaybackException.ERROR_CODE_DECODING_FORMAT_UNSUPPORTED)
  }
  expect(!failures.isRemembered("vid-sw") && failures.isRemembered("cap-69"), "LRU bound evicts oldest")

  // Real VideoDecoderSelector: tunneling query isolation, leaveOut fallback order, sound-only guard, clear
  val c1 = MediaCodecInfo("c2.qti.avc.decoder", MimeTypes.VIDEO_H264)
  val c2 = MediaCodecInfo("c2.android.avc.decoder", MimeTypes.VIDEO_H264)
  val selector = VideoDecoderSelector { mime, _, tunneling ->
    if (mime != MimeTypes.VIDEO_H264) emptyList()
    else if (tunneling) listOf(c1)
    else listOf(c1, c2)
  }
  expect(selector.getDecoderInfos(MimeTypes.VIDEO_H264, false, true) == listOf(c1), "tunneling query returns tunneling list")
  expect(!selector.leaveOut(c1, RuntimeException("decoder failed")), "tunneling query did not overwrite normal decoder list")
  expect(selector.getDecoderInfos(MimeTypes.VIDEO_H264, false, false) == listOf(c1, c2), "initial normal decoder list")
  expect(selector.leaveOut(c1, RuntimeException("decoder failed")), "leaveOut succeeds when next decoder exists")
  expect(selector.getDecoderInfos(MimeTypes.VIDEO_H264, false, false) == listOf(c2), "failed hardware decoder left out")
  expect(!selector.leaveOut(c2, RuntimeException("decoder failed")), "cannot leave out the last remaining decoder")
  expect(selector.getDecoderInfos(MimeTypes.VIDEO_H264, false, false) == listOf(c2), "last decoder retained so video is not sound-only")
  selector.clear()
  expect(selector.getDecoderInfos(MimeTypes.VIDEO_H264, false, false) == listOf(c1, c2), "clear restores all decoders")

  println("HLS production checks passed: $checks (real Media3 MIME/Android Uri, not media decoding)")
}
