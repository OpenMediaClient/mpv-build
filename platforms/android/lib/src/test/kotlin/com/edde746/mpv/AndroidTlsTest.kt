package com.edde746.mpv

import java.security.KeyStore
import java.security.cert.CertificateException
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AndroidTlsTest {
    private val leaf = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm())
        .apply { init(null as KeyStore?) }.trustManagers.filterIsInstance<X509TrustManager>().single().acceptedIssuers.first()

    @Test fun eachHostGetsAnIndependentDecision() {
        val checked = mutableListOf<String>()
        fun connect(host: String) = AndroidTls.check(host, arrayOf(leaf.encoded)) { chain, auth, name ->
            assertEquals(leaf, chain.single())
            assertEquals(leaf.publicKey.algorithm, auth)
            checked.add(name)
            if (name != "private.test") throw CertificateException("user root excluded")
        }
        assertTrue(connect("private.test"))
        assertFalse(connect("fixed.test"))
        assertTrue(connect("private.test"))
        assertEquals(listOf("private.test", "fixed.test", "private.test"), checked)
    }

    @Test fun unavailableTrustAndMalformedInputFailClosed() {
        assertFalse(AndroidTls.check("private.test", arrayOf(leaf.encoded)) { _, _, _ -> error("no trust manager") })
        assertFalse(AndroidTls.check("", arrayOf(leaf.encoded)) { _, _, _ -> })
        assertFalse(AndroidTls.check("fixed.test", emptyArray()) { _, _, _ -> })
        assertFalse(AndroidTls.check("fixed.test", arrayOf(byteArrayOf(0))) { _, _, _ -> })
    }
}
