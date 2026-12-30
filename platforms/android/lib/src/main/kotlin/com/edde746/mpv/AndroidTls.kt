package com.edde746.mpv

import android.net.http.X509TrustManagerExtensions
import java.security.KeyStore
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

/**
 * Called by FFmpeg for a verified TLS client without an explicit CA bundle.
 * OpenSSL checks the leaf's DNS name or IP. Give Android the actual destination
 * on every connection so its network security config can choose the trust anchors.
 * Local media never initializes a trust manager or writes a certificate file.
 */
internal object AndroidTls {
    @JvmStatic
    fun verify(host: String, certificates: Array<ByteArray>): Boolean =
        check(host, certificates) { chain, authType, name ->
            val factory = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
            factory.init(null as KeyStore?)
            val manager = factory.trustManagers.filterIsInstance<X509TrustManager>().single()
            val trusted = X509TrustManagerExtensions(manager).checkServerTrusted(chain, authType, name)
            require(trusted.isNotEmpty())
        }

    internal fun check(
        host: String,
        certificates: Array<ByteArray>,
        validate: (Array<X509Certificate>, String, String) -> Unit,
    ): Boolean {
        if (host.isEmpty() || certificates.isEmpty()) return false
        return try {
            val factory = CertificateFactory.getInstance("X.509")
            val chain = Array(certificates.size) {
                factory.generateCertificate(certificates[it].inputStream()) as X509Certificate
            }
            validate(chain, chain.first().publicKey.algorithm, host)
            true
        } catch (_: Exception) {
            // Trust rejection and provider failures are both terminal for this connection.
            false
        }
    }
}
