// SPDX-License-Identifier: GPL-3.0-only

package org.havoicepresence.simpmusicbridge

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertNull

class BridgeConfigTest {
    @Test
    fun `defaults to loopback anonymous service`() {
        val config = loadBridgeConfig(emptyMap()) { error("secret reader should not run") }

        assertEquals("127.0.0.1", config.host)
        assertEquals(8098, config.port)
        assertEquals("unknown", config.simpmusicCoreCommit)
        assertNull(config.apiToken)
    }

    @Test
    fun `loads bridge token from secret file`() {
        val config =
            loadBridgeConfig(
                mapOf("SIMPMUSIC_BRIDGE_TOKEN_FILE" to "/run/secrets/bridge-token"),
            ) { path ->
                assertEquals("/run/secrets/bridge-token", path)
                "  local-network-secret\n"
            }

        assertEquals("local-network-secret", config.apiToken)
    }

    @Test
    fun `rejects ambiguous bridge token sources`() {
        assertFailsWith<IllegalArgumentException> {
            loadBridgeConfig(
                mapOf(
                    "SIMPMUSIC_BRIDGE_TOKEN" to "inline",
                    "SIMPMUSIC_BRIDGE_TOKEN_FILE" to "/run/secrets/bridge-token",
                ),
            ) { "file" }
        }
    }

    @Test
    fun `rejects youtube cookie mode until upstream logging is safe`() {
        val error =
            assertFailsWith<IllegalArgumentException> {
                loadBridgeConfig(
                    mapOf("SIMPMUSIC_YOUTUBE_COOKIE_FILE" to "/data/youtube.cookies.txt"),
                ) { "cookie" }
            }

        assertEquals(true, error.message?.contains("expose authenticated request headers"))
    }
}
