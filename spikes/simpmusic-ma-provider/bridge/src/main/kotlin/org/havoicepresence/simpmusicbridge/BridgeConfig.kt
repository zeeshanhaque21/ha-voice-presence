// SPDX-License-Identifier: GPL-3.0-only

package org.havoicepresence.simpmusicbridge

import java.nio.file.Files
import java.nio.file.Path

internal data class BridgeConfig(
    val host: String,
    val port: Int,
    val apiToken: String?,
    val simpmusicCoreCommit: String,
)

internal fun loadBridgeConfig(
    environment: Map<String, String> = System.getenv(),
    readSecret: (String) -> String = { Files.readString(Path.of(it)) },
): BridgeConfig {
    val youtubeCookieFile = environment["SIMPMUSIC_YOUTUBE_COOKIE_FILE"]?.trim().orEmpty()
    require(youtubeCookieFile.isEmpty()) {
        "YouTube cookie authentication is disabled because the pinned SimpMusic core can expose authenticated request headers in logs"
    }

    val inlineToken = environment["SIMPMUSIC_BRIDGE_TOKEN"]?.trim()?.takeIf { it.isNotEmpty() }
    val tokenFile = environment["SIMPMUSIC_BRIDGE_TOKEN_FILE"]?.trim()?.takeIf { it.isNotEmpty() }
    require(inlineToken == null || tokenFile == null) {
        "Set only one of SIMPMUSIC_BRIDGE_TOKEN or SIMPMUSIC_BRIDGE_TOKEN_FILE"
    }
    val fileToken = tokenFile?.let(readSecret)?.trim()?.takeIf { it.isNotEmpty() }
    require(tokenFile == null || fileToken != null) {
        "SIMPMUSIC_BRIDGE_TOKEN_FILE must contain a non-empty token"
    }

    return BridgeConfig(
        host = environment["SIMPMUSIC_BRIDGE_HOST"]?.trim()?.takeIf { it.isNotEmpty() } ?: "127.0.0.1",
        port = environment["SIMPMUSIC_BRIDGE_PORT"]?.toIntOrNull() ?: 8098,
        apiToken = inlineToken ?: fileToken,
        simpmusicCoreCommit = environment["SIMPMUSIC_CORE_COMMIT"]?.trim()?.takeIf { it.isNotEmpty() } ?: "unknown",
    )
}
