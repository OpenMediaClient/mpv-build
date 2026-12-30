package com.edde746.mpv

/**
 * Configuration of one native session before `mpv_initialize`, handed to the `configure` block of
 * [MpvPlayer.create] on the creating thread. Every write names that session. Options set in this block take
 * precedence over the library's Android TV subtitle plane defaults.
 */
class MpvPlayerConfig internal constructor(private val session: Long) {
    /**
     * Sets an mpv option (`mpv_set_option_string`), as on mpv's command line without the leading dashes.
     *
     * @throws MpvException when mpv refuses the option or its value.
     */
    fun setOption(name: String, value: String) {
        val result = MpvPlayer.setOptionString(session, name, value)
        if (result < 0) {
            // Values can contain authorization headers or signed playback URLs.
            throw MpvException("Failed to set option '$name': error $result")
        }
    }

    /**
     * Sets the minimum level of the log lines delivered as [MpvEvent.LogMessage] (`mpv_request_log_messages`:
     * `no`, `fatal`, `error`, `warn`, `info`, `v`, `debug`, `trace`). A new session starts at `warn`.
     *
     * @throws MpvException when mpv refuses the level.
     */
    fun setLogLevel(level: String) {
        MpvPlayer.requestLogMessages(session, level)
    }
}
